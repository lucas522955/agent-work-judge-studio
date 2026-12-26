#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gateway.py — 通用透明 LLM / Agent API 反向代理网关（兼容 OpenAI / Responses / Anthropic 协议与所有中转站）。

核心能力（零外部依赖，纯标准库 http.client + ssl）：
  1. 透明流式转发（SSE 边收边透传，零额外首字阻塞）+ 精确毫秒级 TTFT / Latency 测量；
  2. 全协议解析：
     - OpenAI Chat Completions（`/v1/chat/completions`）：JSON 与 SSE 流式响应、cached_tokens 增量口径、tool_calls；
     - OpenAI Responses API（`/v1/responses`）：JSON 与 SSE 流式响应、function_call；
     - Anthropic Messages API（`/v1/messages`）：JSON 与 SSE 流式响应、tool_use / tool_result（原生兼容 Claude Code）；
  3. 自动从线协议提取工具调用与返回，无需目标 Agent 安装任何插件即可实现 AST 算法画像 + SEC-01~05 安全监测 + SPRT/CUSUM 漂移检验；
  4. 多中转站路由（URL 前缀 `/relay/<id>/v1/...`、请求头 `X-AWJ-Upstream` / `X-AWJ-Upstream-URL`、默认中转站）+ 防自环保护。
"""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import ssl
import time
import urllib.parse
from typing import Callable

from . import bootstrap_paths
from .relays import RelayRegistry

bootstrap_paths()
from rtdetect.live import AgentMonitor, GuardBlockedError, clean_human_text, extract_title_from_text  # noqa: E402
from rtdetect.proxy import _parse_response  # noqa: E402

_HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length",
    "accept-encoding",  # 保持明文 JSON/SSE，避免 gzip 干扰流式解析与零延迟透传
}
_AWJ_CONTROL_HEADERS = {
    "x-awj-session", "x-awj-agent", "x-awj-upstream", "x-awj-upstream-url",
    "x-awj-title", "x-awj-enforce",
}
_PROXY_ROUTE_RE = re.compile(r"^(?:/relay/(?P<relay>[A-Za-z0-9._-]+))?(?P<path>/v1/.*)$")


def match_proxy_route(raw_path: str) -> tuple[str | None, str] | None:
    """识别通用代理路由：`/v1/...` 或 `/relay/<relay_id>/v1/...`。"""
    parsed = urllib.parse.urlparse(raw_path)
    m = _PROXY_ROUTE_RE.match(parsed.path)
    if not m:
        return None
    relay_id = m.group("relay")
    upstream_path = m.group("path") + (f"?{parsed.query}" if parsed.query else "")
    return relay_id, upstream_path


def _extract_text_from_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for blk in content:
            if isinstance(blk, str):
                parts.append(blk)
            elif isinstance(blk, dict):
                if blk.get("type") in ("text", "input_text", "output_text") and isinstance(blk.get("text"), str):
                    parts.append(blk["text"])
                elif isinstance(blk.get("content"), str):
                    parts.append(blk["content"])
        return "\n".join(parts)
    return ""


def _extract_first_user_prompt(req_body: dict) -> str:
    # OpenAI / Anthropic messages[]
    msgs = req_body.get("messages")
    if isinstance(msgs, list):
        for msg in msgs:
            if isinstance(msg, dict) and msg.get("role") == "user":
                txt = clean_human_text(_extract_text_from_content(msg.get("content")), max_len=300)
                if txt:
                    return txt
    # OpenAI Responses API input
    inp = req_body.get("input")
    if isinstance(inp, str):
        return clean_human_text(inp, max_len=300)
    if isinstance(inp, list):
        for item in inp:
            if isinstance(item, dict) and item.get("role") == "user":
                txt = clean_human_text(_extract_text_from_content(item.get("content")), max_len=300)
                if txt:
                    return txt
    return ""


def _infer_session_id(req_body: dict, headers: dict, relay_label: str) -> str:
    explicit = headers.get("x-awj-session")
    if explicit and str(explicit).strip():
        return re.sub(r"[^A-Za-z0-9._-]+", "-", str(explicit).strip())[:64]
    meta = req_body.get("metadata") if isinstance(req_body.get("metadata"), dict) else {}
    if meta.get("session_id"):
        return re.sub(r"[^A-Za-z0-9._-]+", "-", str(meta["session_id"]).strip())[:64]
    if meta.get("user_id"):
        uid = str(meta["user_id"]).strip()
        h = hashlib.sha256(uid.encode("utf-8")).hexdigest()[:12]
        return f"proxy-{h}"
    first_prompt = _extract_first_user_prompt(req_body)
    ua = str(headers.get("user-agent") or "").split("/")[0][:24]
    seed = f"{relay_label}|{ua}|{first_prompt[:120]}" if first_prompt else f"{relay_label}|{ua}|{int(time.time() // 1800)}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    return f"proxy-{digest}"


def _extract_client_agent_id(headers: dict) -> str:
    explicit = headers.get("x-awj-agent")
    if explicit and str(explicit).strip():
        return str(explicit).strip()[:48]
    ua = str(headers.get("user-agent") or "").strip()
    low = ua.lower()
    if "claude" in low:
        return "claude-code"
    if "cursor" in low:
        return "cursor-agent"
    if "cline" in low:
        return "cline-agent"
    if "codex" in low:
        return "codex-agent"
    if "openai" in low:
        return "openai-sdk"
    if "anthropic" in low:
        return "anthropic-sdk"
    return (ua.split("/")[0].strip()[:32] or "proxy-agent") if ua else "proxy-agent"


def _parse_anthropic_response(raw: bytes, headers: dict) -> tuple[dict, dict]:
    """将 Anthropic /v1/messages 的 JSON 或 SSE 流响应归一化为统一信封格式，供检测器与算法画像消费。"""
    if not raw:
        return {}, {"response_bytes": 0, "protocol": "anthropic"}
    ct = str(headers.get("content-type") or "").lower()
    extra = {"response_bytes": len(raw), "protocol": "anthropic"}

    if "text/event-stream" in ct:
        model = None
        usage: dict = {}
        text_parts: list[str] = []
        tool_blocks: dict[int, dict] = {}
        for line in raw.decode("utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if not data_str or data_str == "[DONE]":
                continue
            try:
                ev = json.loads(data_str)
            except ValueError:
                continue
            etype = ev.get("type")
            if etype == "message_start":
                msg = ev.get("message") or {}
                model = msg.get("model") or model
                if isinstance(msg.get("usage"), dict):
                    usage.update(msg["usage"])
            elif etype == "content_block_start":
                idx = int(ev.get("index", 0))
                cb = ev.get("content_block") or {}
                if cb.get("type") == "tool_use":
                    tool_blocks[idx] = {"id": cb.get("id"), "name": cb.get("name"), "input_raw": ""}
            elif etype == "content_block_delta":
                idx = int(ev.get("index", 0))
                delta = ev.get("delta") or {}
                if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
                    text_parts.append(delta["text"])
                elif delta.get("type") == "input_json_delta" and idx in tool_blocks:
                    tool_blocks[idx]["input_raw"] += str(delta.get("partial_json") or "")
            elif etype == "message_delta":
                if isinstance(ev.get("usage"), dict):
                    usage.update(ev["usage"])
        prompt_tok = int(usage.get("input_tokens") or 0)
        comp_tok = int(usage.get("output_tokens") or 0)
        tool_calls = []
        for idx in sorted(tool_blocks):
            tb = tool_blocks[idx]
            tool_calls.append({
                "id": tb.get("id"),
                "type": "function",
                "function": {"name": tb.get("name") or "tool", "arguments": tb.get("input_raw") or "{}"},
            })
        msg_obj: dict = {"role": "assistant", "content": "".join(text_parts)}
        if tool_calls:
            msg_obj["tool_calls"] = tool_calls
        body = {
            "__stream__": True,
            "model": model,
            "choices": [{"message": msg_obj}],
            "usage": {
                "prompt_tokens": prompt_tok,
                "completion_tokens": comp_tok,
                "total_tokens": prompt_tok + comp_tok,
            },
        }
        return body, extra

    try:
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return {"raw_text": raw.decode("utf-8", errors="replace")[:2000]}, extra
    if not isinstance(parsed, dict):
        return {}, extra

    text_parts = []
    tool_calls = []
    for blk in parsed.get("content") or []:
        if not isinstance(blk, dict):
            continue
        if blk.get("type") == "text" and isinstance(blk.get("text"), str):
            text_parts.append(blk["text"])
        elif blk.get("type") == "tool_use":
            tool_calls.append({
                "id": blk.get("id"),
                "type": "function",
                "function": {
                    "name": blk.get("name") or "tool",
                    "arguments": json.dumps(blk.get("input") or {}, ensure_ascii=False),
                },
            })
    usage = parsed.get("usage") if isinstance(parsed.get("usage"), dict) else {}
    prompt_tok = int(usage.get("input_tokens") or 0)
    comp_tok = int(usage.get("output_tokens") or 0)
    msg_obj = {"role": "assistant", "content": "\n".join(text_parts)}
    if tool_calls:
        msg_obj["tool_calls"] = tool_calls
    body = {
        "model": parsed.get("model"),
        "choices": [{"message": msg_obj}],
        "usage": {
            "prompt_tokens": prompt_tok,
            "completion_tokens": comp_tok,
            "total_tokens": prompt_tok + comp_tok,
        },
    }
    return body, extra


def _parse_openai_responses(raw: bytes, headers: dict) -> tuple[dict, dict]:
    """将 OpenAI /v1/responses 的 JSON 或 SSE 流响应归一化为统一信封格式。"""
    if not raw:
        return {}, {"response_bytes": 0, "protocol": "openai_responses"}
    ct = str(headers.get("content-type") or "").lower()
    extra = {"response_bytes": len(raw), "protocol": "openai_responses"}
    if "text/event-stream" in ct:
        model = None
        usage: dict = {}
        parts: list[str] = []
        for line in raw.decode("utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            ds = line[5:].strip()
            if not ds or ds == "[DONE]":
                continue
            try:
                ev = json.loads(ds)
            except ValueError:
                continue
            if ev.get("type") == "response.output_text.delta" and isinstance(ev.get("delta"), str):
                parts.append(ev["delta"])
            elif ev.get("type") in ("response.completed", "response.created"):
                resp = ev.get("response") or {}
                model = resp.get("model") or model
                if isinstance(resp.get("usage"), dict):
                    usage = resp["usage"]
        p_tok = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
        c_tok = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
        return {
            "__stream__": True,
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": "".join(parts)}}],
            "usage": {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": p_tok + c_tok},
        }, extra

    try:
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return {}, extra
    if not isinstance(parsed, dict):
        return {}, extra
    text = parsed.get("output_text") or ""
    if not text:
        chunks = []
        for item in parsed.get("output") or []:
            if isinstance(item, dict):
                chunks.append(_extract_text_from_content(item.get("content")))
        text = "\n".join(c for c in chunks if c)
    usage = parsed.get("usage") if isinstance(parsed.get("usage"), dict) else {}
    p_tok = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
    c_tok = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
    return {
        "model": parsed.get("model"),
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": p_tok, "completion_tokens": c_tok, "total_tokens": p_tok + c_tok},
    }, extra


def _normalize_openai_cached_usage(resp_body: dict) -> dict:
    """当 OpenAI / DeepSeek 返回 cached_tokens 时，按增量口径归一化避免缓存膨胀误报。"""
    usage = resp_body.get("usage")
    if not isinstance(usage, dict):
        return resp_body
    details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    cached = int(details.get("cached_tokens") or usage.get("prompt_cache_hit_tokens") or 0)
    if cached > 0 and isinstance(usage.get("prompt_tokens"), int):
        inc_p = max(0, usage["prompt_tokens"] - cached)
        comp = int(usage.get("completion_tokens") or 0)
        usage = dict(usage)
        usage["prompt_tokens"] = inc_p
        usage["total_tokens"] = inc_p + comp
        resp_body = dict(resp_body)
        resp_body["usage"] = usage
    return resp_body


def _extract_wire_tool_events(req_body: dict, resp_body: dict) -> list[tuple[str, dict, str]]:
    """从请求末条 tool_result 与响应 tool_calls 自动提取工具行为（免插件也能做 AST 算法画像与安全扫描）。"""
    events: list[tuple[str, dict, str]] = []
    # 1) 检查请求中最新提交的工具返回（OpenAI role=tool 或 Anthropic tool_result）
    msgs = req_body.get("messages") if isinstance(req_body.get("messages"), list) else []
    if msgs:
        tail_tools = []
        for m in reversed(msgs):
            if not isinstance(m, dict):
                break
            role = m.get("role")
            if role == "tool":
                tail_tools.append((str(m.get("name") or "tool"), {}, _extract_text_from_content(m.get("content"))))
                continue
            if role == "user" and isinstance(m.get("content"), list):
                found_tr = False
                for blk in m["content"]:
                    if isinstance(blk, dict) and blk.get("type") == "tool_result":
                        found_tr = True
                        tail_tools.append(("tool_result", {"tool_use_id": blk.get("tool_use_id")}, _extract_text_from_content(blk.get("content"))))
                if found_tr:
                    continue
            break
        events.extend(reversed(tail_tools))

    # 2) 检查模型响应发起的 tool_calls（捕获写入代码/执行命令入参，第一时间做 AST 算法与安全检测）
    for choice in resp_body.get("choices") or []:
        msg = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(msg, dict):
            continue
        for tc in msg.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
            tname = str(fn.get("name") or "tool")
            raw_args = fn.get("arguments")
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args)
                except ValueError:
                    parsed_args = {"raw": raw_args}
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                parsed_args = {}
            events.append((tname, parsed_args, ""))
    return events


class UniversalProxyGateway:
    """零依赖、流式透传的多协议通用 API 代理网关。"""

    def __init__(
        self,
        registry: RelayRegistry,
        get_monitor: Callable[..., AgentMonitor],
        *,
        self_port: int = 8780,
        default_enforce: bool = False,
        timeout_sec: float = 120.0,
    ) -> None:
        self.registry = registry
        self.get_monitor = get_monitor
        self.self_port = int(self_port)
        self.default_enforce = bool(default_enforce)
        self.timeout_sec = float(timeout_sec)

    def _build_upstream_headers(self, in_headers: dict[str, str], stored_api_key: str | None, is_anthropic: bool) -> dict[str, str]:
        out: dict[str, str] = {}
        for k, v in in_headers.items():
            lk = k.lower()
            if lk in _HOP_BY_HOP or lk in _AWJ_CONTROL_HEADERS:
                continue
            out[k] = v
        # 若客户端未传认证头且用户在中转站里配置了静态 Key，则自动补齐
        has_auth = any(k.lower() in ("authorization", "x-api-key") for k in out)
        if not has_auth and stored_api_key:
            if is_anthropic:
                out["x-api-key"] = stored_api_key
            else:
                out["Authorization"] = f"Bearer {stored_api_key}"
        return out

    def _open_connection(self, parsed: urllib.parse.ParseResult) -> http.client.HTTPConnection:
        host = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if host in ("127.0.0.1", "localhost", "::1") and port == self.self_port:
            raise ValueError(f"检测到代理自环：目标上游 {parsed.geturl()} 指向本代理自身端口 {self.self_port}")
        if parsed.scheme == "https":
            ctx = ssl.create_default_context()
            return http.client.HTTPSConnection(host, port, timeout=self.timeout_sec, context=ctx)
        return http.client.HTTPConnection(host, port, timeout=self.timeout_sec)

    def forward(
        self,
        handler,
        *,
        method: str,
        raw_path: str,
        body_bytes: bytes,
    ) -> None:
        """透明代理单个 HTTP 请求：流式透传上游响应并异步/同步记入 AWJ 监测会话。"""
        matched = match_proxy_route(raw_path)
        if matched is None:
            self._write_error(handler, 404, "unknown_proxy_route", f"Unsupported route: {raw_path}")
            return
        relay_id, upstream_subpath = matched
        in_headers = {k: v for k, v in handler.headers.items()}
        low_headers = {k.lower(): v for k, v in in_headers.items()}

        try:
            relay_label, base_url, stored_key = self.registry.resolve(
                relay_id=relay_id,
                header_relay=low_headers.get("x-awj-upstream"),
                header_url=low_headers.get("x-awj-upstream-url"),
            )
        except (KeyError, ValueError) as exc:
            self._write_error(handler, 400, "relay_config_error", str(exc))
            return

        is_anthropic = upstream_subpath.startswith("/v1/messages")
        is_responses = upstream_subpath.startswith("/v1/responses")
        is_llm_inference = method.upper() == "POST" and (
            upstream_subpath.startswith("/v1/chat/completions")
            or is_anthropic
            or is_responses
        )

        req_json: dict = {}
        if body_bytes and is_llm_inference:
            try:
                parsed_req = json.loads(body_bytes.decode("utf-8"))
                if isinstance(parsed_req, dict):
                    req_json = parsed_req
            except (UnicodeDecodeError, json.JSONDecodeError):
                req_json = {}

        enforce_flag = self.default_enforce or str(low_headers.get("x-awj-enforce") or "").lower() in ("1", "true", "on")
        mon: AgentMonitor | None = None
        if is_llm_inference:
            sid = _infer_session_id(req_json, low_headers, relay_label)
            agent_id = _extract_client_agent_id(low_headers)
            mon = self.get_monitor(sid, agent_id=agent_id, enforce=enforce_flag)
            title_hdr = urllib.parse.unquote(low_headers.get("x-awj-title") or "").strip()
            first_prompt = _extract_first_user_prompt(req_json)
            if title_hdr or first_prompt:
                mon.set_session_meta(
                    title=title_hdr or extract_title_from_text(first_prompt, max_len=36),
                    task_summary=first_prompt,
                )
            # 强制模式下先过 RuntimeGuard 闸门
            if enforce_flag:
                verdict = mon.guard.check_request(mon.session_id)
                if not verdict.allowed:
                    self._write_error(
                        handler,
                        403,
                        "awj_guard_blocked",
                        f"Agent Work Judge blocked this session ({verdict.reason}).",
                        extra={"reason": verdict.reason, "retry_after_ms": verdict.retry_after_ms},
                    )
                    return

        # 组装上游完整路径（保留 base_url 可能带有的子路径，如 https://openrouter.ai/api + /v1/chat/completions）
        parsed_base = urllib.parse.urlparse(base_url)
        base_prefix = parsed_base.path.rstrip("/")
        full_upstream_path = f"{base_prefix}{upstream_subpath}"
        fwd_headers = self._build_upstream_headers(in_headers, stored_key, is_anthropic)
        if body_bytes:
            fwd_headers["Content-Length"] = str(len(body_bytes))

        started = time.perf_counter()
        ttft_ms: int | None = None
        resp_chunks: list[bytes] = []
        resp_status = 502
        resp_headers: dict[str, str] = {}
        err_code: str | None = None

        conn: http.client.HTTPConnection | None = None
        try:
            conn = self._open_connection(parsed_base)
            conn.request(method.upper(), full_upstream_path, body=body_bytes or None, headers=fwd_headers)
            upstream_resp = conn.getresponse()
            resp_status = upstream_resp.status
            resp_headers = {k.lower(): v for k, v in upstream_resp.getheaders()}

            # 立刻向下游写响应头（流式 SSE 零等待！）
            handler.send_response(resp_status)
            handler.send_header("X-AWJ-Relay", relay_label)
            if mon is not None:
                handler.send_header("X-AWJ-Session", mon.session_id)
            for hk, hv in upstream_resp.getheaders():
                lhk = hk.lower()
                if lhk in _HOP_BY_HOP:
                    continue
                handler.send_header(hk, hv)
            handler.end_headers()

            is_stream = "text/event-stream" in resp_headers.get("content-type", "").lower()
            chunk_size = 1024 if is_stream else 16384
            while True:
                chunk = upstream_resp.read(chunk_size)
                if not chunk:
                    break
                if ttft_ms is None:
                    ttft_ms = int((time.perf_counter() - started) * 1000)
                resp_chunks.append(chunk)
                try:
                    handler.wfile.write(chunk)
                    handler.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
        except Exception as exc:
            err_code = type(exc).__name__
            if not resp_chunks and resp_status == 502:
                self._write_error(handler, 502, "upstream_gateway_error", f"上游中转站请求失败 ({relay_label}): {exc}")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        if mon is not None:
            raw_resp = b"".join(resp_chunks)
            if is_anthropic:
                parsed_resp, extra = _parse_anthropic_response(raw_resp, resp_headers)
            elif is_responses:
                parsed_resp, extra = _parse_openai_responses(raw_resp, resp_headers)
            else:
                parsed_resp, extra = _parse_response(raw_resp, resp_headers)
                parsed_resp = _normalize_openai_cached_usage(parsed_resp)

            # 将统一归一化后的请求/响应送入 AgentMonitor（触发全套 MDL/QTA/BHV/SEC/SPRT/CUSUM + 算法画像）
            norm_req = dict(req_json)
            if is_responses and "messages" not in norm_req:
                norm_req["messages"] = [{"role": "user", "content": _extract_first_user_prompt(req_json)}]
            try:
                mon.llm_call(
                    lambda _b: {
                        "status": resp_status,
                        "headers": resp_headers,
                        "body": parsed_resp,
                        "ttft_ms": ttft_ms,
                        "error_code": err_code,
                        "evidence_extra": extra,
                    },
                    body=norm_req,
                    upstream_provider=relay_label,
                    route=upstream_subpath.split("?", 1)[0],
                )
            except GuardBlockedError:
                pass
            except Exception:
                pass

            # 自动提取线协议里的工具调用/返回，免插件捕获 AST 算法与安全事件
            for tname, targs, tres in _extract_wire_tool_events(req_json, parsed_resp):
                try:
                    mon.tool_call(tname, targs, tres)
                except GuardBlockedError:
                    break
                except Exception:
                    continue

    @staticmethod
    def _write_error(handler, status: int, code: str, message: str, *, extra: dict | None = None) -> None:
        payload = {"error": {"type": code, "code": code, "message": message, **(extra or {})}}
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Access-Control-Allow-Origin", "*")
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)
