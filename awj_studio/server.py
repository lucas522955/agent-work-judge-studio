#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""server.py — 统一独立软件服务端（API 透明反向代理 + 标准 MCP HTTP 端点 + Live Monitor Studio Web 控制台）。

单端口全功能路由（默认 http://127.0.0.1:8780）：
  - GET  /                                → 独立版 3 标签 Studio Web 控制台
  - POST /v1/chat/completions             → OpenAI 兼容透明代理（JSON + SSE 流式透传）
  - POST /v1/responses                    → OpenAI Responses API 透明代理
  - POST /v1/messages                     → Anthropic Messages API 透明代理（兼容 Claude Code）
  - *    /relay/<relay_id>/v1/*           → 指定中转站路由透明代理
  - POST /mcp                             → 标准 MCP Streamable HTTP JSON-RPC 2.0 端点
  - GET/POST/DELETE /api/relays*          → 中转站管理与诚实度/性能体检接口
  - GET/POST /api/sessions, /api/ingest, /api/check, /api/session/<id>/* → 兼容原 Live UI 与 DSH 插件接口
"""
from __future__ import annotations

import json
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, bootstrap_paths
from .gateway import UniversalProxyGateway, match_proxy_route
from .mcp_server import AWJMCPServer
from .relays import RelayRegistry, compute_relay_health
from .studio_ui import STUDIO_HTML

bootstrap_paths()
from rtdetect.live import AgentMonitor, GuardBlockedError  # noqa: E402
from rtdetect.live_ui import (  # noqa: E402
    MAX_REQUEST_BODY_BYTES,
    _PayloadTooLargeError,
    _read_session_state,
    _run_awj_for_session,
    _scan_sessions,
)
from rtdetect.store import _safe_id  # noqa: E402


def create_universal_server(
    data_dir: str | Path,
    *,
    host: str = "127.0.0.1",
    port: int = 8780,
    default_upstream: str | None = None,
    enforce: bool = False,
) -> ThreadingHTTPServer:
    data_path = Path(data_dir).resolve()
    runs_root = data_path / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)

    registry = RelayRegistry(data_path, default_upstream=default_upstream)
    monitors: dict[str, AgentMonitor] = {}
    monitors_lock = threading.Lock()

    def _get_monitor(session_id: str, *, agent_id: str = "proxy-agent", enforce_flag: bool | None = None, enforce: bool | None = None) -> AgentMonitor:
        eff_enforce = bool(enforce_flag if enforce_flag is not None else (enforce if enforce is not None else False))
        sid = _safe_id(session_id, "session_id")
        with monitors_lock:
            mon = monitors.get(sid)
            if mon is None:
                mon = AgentMonitor(sid, agent_id=agent_id, root=runs_root, enforce=eff_enforce)
                monitors[sid] = mon
            elif eff_enforce and not mon.enforce:
                mon.set_enforce(True)
            return mon

    # 延后绑定真实端口（支持 port=0 单元测试动态分配端口）
    server_box: dict = {"port": int(port)}
    gateway = UniversalProxyGateway(registry, _get_monitor, self_port=int(port), default_enforce=bool(enforce))
    mcp_srv = AWJMCPServer(runs_root, data_dir=data_path, base_url=f"http://{host}:{port}", registry=registry)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return None

        def _send_cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, Authorization, x-api-key, anthropic-version, anthropic-beta, "
                "X-AWJ-Session, X-AWJ-Agent, X-AWJ-Upstream, X-AWJ-Upstream-URL, X-AWJ-Title, X-AWJ-Enforce",
            )

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors()
            self.end_headers()

        def _send_json(self, payload: dict, status: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_body_bytes(self) -> bytes:
            raw_len = self.headers.get("Content-Length") or "0"
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError(f"非法 Content-Length: {raw_len!r}") from exc
            if length < 0:
                raise ValueError("Content-Length 不得为负数")
            if length > MAX_REQUEST_BODY_BYTES:
                raise _PayloadTooLargeError(f"请求体超过上限 {MAX_REQUEST_BODY_BYTES} 字节")
            return self.rfile.read(length) if length > 0 else b""

        def _read_json_body(self) -> dict:
            raw = self._read_body_bytes()
            if not raw:
                return {}
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"非法 JSON 请求体：{exc}") from exc
            if not isinstance(data, dict):
                raise ValueError("JSON 请求体顶层必须为对象")
            return data

        def do_GET(self) -> None:
            if match_proxy_route(self.path) is not None:
                gateway.self_port = server_box["port"]
                gateway.forward(self, method="GET", raw_path=self.path, body_bytes=b"")
                return

            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path in ("/", "/index.html"):
                raw = STUDIO_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self._send_cors()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/health":
                self._send_json({
                    "ok": True,
                    "service": "agent-work-judge-studio",
                    "version": __version__,
                    "capabilities": ["proxy_openai", "proxy_responses", "proxy_anthropic", "mcp_http", "mcp_stdio", "live_studio", "auto_judge"],
                    "default_relay": registry.get_default(),
                })
                return

            if path == "/api/relays":
                self._send_json({"ok": True, "relays": registry.list_relays()})
                return

            if path == "/api/relays/health":
                self._send_json({"ok": True, "relays": compute_relay_health(runs_root, registry)})
                return

            if path == "/api/sessions":
                self._send_json({"sessions": _scan_sessions(runs_root)})
                return

            if path.startswith("/api/session/"):
                rest = path[len("/api/session/"):]
                if rest.endswith("/report.html"):
                    sid = urllib.parse.unquote(rest[:-len("/report.html")])
                    try:
                        safe_sid = _safe_id(sid, "session_id")
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, 400)
                        return
                    rpt = runs_root / safe_sid / "awj_run" / "report.html"
                    if not rpt.is_file():
                        self._send_json({"error": "report.html not generated yet"}, 404)
                        return
                    raw = rpt.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self._send_cors()
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return

                sid = urllib.parse.unquote(rest)
                try:
                    st = _read_session_state(runs_root, sid)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                if st is None:
                    self._send_json({"error": "session not found"}, 404)
                    return
                self._send_json(st)
                return

            self._send_json({"error": "not found"}, 404)

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path.startswith("/api/relays/"):
                rid = urllib.parse.unquote(path[len("/api/relays/"):])
                try:
                    deleted = registry.delete(rid)
                except ValueError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 400)
                    return
                if not deleted:
                    self._send_json({"ok": False, "error": "relay not found"}, 404)
                    return
                self._send_json({"ok": True, "deleted": rid})
                return
            self._send_json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            if match_proxy_route(self.path) is not None:
                try:
                    raw_body = self._read_body_bytes()
                except _PayloadTooLargeError as exc:
                    self._send_json({"error": str(exc)}, 413)
                    return
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                gateway.self_port = server_box["port"]
                gateway.forward(self, method="POST", raw_path=self.path, body_bytes=raw_body)
                return

            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            # 标准 MCP Streamable HTTP 端点
            if path == "/mcp":
                try:
                    msg = self._read_json_body()
                except _PayloadTooLargeError as exc:
                    self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": str(exc)}}, 413)
                    return
                except ValueError as exc:
                    self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}, 400)
                    return
                mcp_srv.base_url = f"http://{host}:{server_box['port']}"
                resp = mcp_srv.handle_jsonrpc(msg)
                if resp is None:
                    self.send_response(HTTPStatus.ACCEPTED)
                    self._send_cors()
                    self.end_headers()
                    return
                self._send_json(resp, 200)
                return

            if path == "/api/relays":
                try:
                    body = self._read_json_body()
                    saved = registry.upsert(body)
                    self._send_json({"ok": True, "relay": saved})
                except ValueError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 400)
                return

            if path.startswith("/api/relays/") and path.endswith("/default"):
                rid = urllib.parse.unquote(path[len("/api/relays/"):-len("/default")])
                try:
                    updated = registry.set_default(rid)
                except ValueError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 400)
                    return
                if updated is None:
                    self._send_json({"ok": False, "error": "relay not found"}, 404)
                    return
                self._send_json({"ok": True, "relay": updated})
                return

            if path == "/api/check":
                try:
                    body = self._read_json_body()
                    sid = str(body.get("session_id") or "")
                    check_type = str(body.get("check_type") or "tool")
                    mon = _get_monitor(sid, agent_id=str(body.get("agent_id") or "external-agent"), enforce_flag=bool(body.get("enforce", True)))
                    if check_type == "request":
                        verdict = mon.guard.check_request(mon.session_id)
                    elif check_type == "tool":
                        verdict = mon.preflight_tool(str(body.get("tool") or "tool"), body.get("args"))
                    else:
                        self._send_json({"ok": False, "error": f"unknown check_type: {check_type!r}"}, 400)
                        return
                    if not verdict.allowed:
                        self._send_json({"ok": False, "allowed": False, "reason": verdict.reason, "retry_after_ms": verdict.retry_after_ms, "state": mon.state}, 403)
                        return
                    self._send_json({"ok": True, "allowed": True, "reason": None})
                except _PayloadTooLargeError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 413)
                except ValueError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 400)
                return

            if path == "/api/ingest":
                try:
                    body = self._read_json_body()
                    sid = str(body.get("session_id") or "")
                    etype = str(body.get("event_type") or "")
                    mon = _get_monitor(sid, agent_id=str(body.get("agent_id") or "external-agent"), enforce_flag=bool(body.get("enforce", False)))
                    if body.get("session_title") or body.get("task_summary"):
                        mon.set_session_meta(
                            title=str(body.get("session_title") or "") or None,
                            task_summary=str(body.get("task_summary") or "") or None,
                        )
                    if etype == "pre_tool_call":
                        mon.pre_tool_call(str(body.get("tool") or "tool"), body.get("args"))
                    elif etype == "tool_call":
                        mon.tool_call(str(body.get("tool") or "tool"), body.get("args"), body.get("result"))
                    elif etype == "llm_call":
                        req_body = body.get("request") if isinstance(body.get("request"), dict) else {
                            "model": body.get("requested_model") or "deepseek-chat",
                            "messages": [{"role": "user", "content": str(body.get("prompt") or "")}],
                        }
                        resp_body = body.get("response") if isinstance(body.get("response"), dict) else {
                            "model": body.get("served_model") or body.get("requested_model") or "deepseek-chat",
                            "choices": [{"message": {"content": str(body.get("output") or "")}}],
                            "usage": body.get("usage") or {},
                        }
                        mon.llm_call(
                            lambda _b, rb=resp_body: {"status": int(body.get("status", 200)), "headers": {}, "body": rb},
                            body=req_body,
                            upstream_provider=body.get("upstream_provider"),
                            route=body.get("route") or "/v1/chat/completions",
                        )
                    elif etype == "progress":
                        mon.progress(str(body.get("kind") or "step"), body.get("detail"))
                    elif etype == "session_end":
                        with mon._lock:
                            mon._status = "completed" if mon._status == "running" else mon._status
                        if body.get("auto_awj"):
                            mon.run_awj()
                        else:
                            mon.sync_state()
                    else:
                        self._send_json({"ok": False, "error": f"unknown event_type: {etype!r}"}, 400)
                        return
                    self._send_json({"ok": True, "allowed": True, "state": mon.state})
                except GuardBlockedError as exc:
                    self._send_json({"ok": False, "allowed": False, "reason": exc.verdict.reason, "retry_after_ms": exc.verdict.retry_after_ms}, 403)
                except _PayloadTooLargeError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 413)
                except ValueError as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 400)
                return

            if path.startswith("/api/session/") and path.endswith("/auto-judge"):
                sid = urllib.parse.unquote(path[len("/api/session/"):-len("/auto-judge")])
                try:
                    safe_sid = _safe_id(sid, "session_id")
                    with monitors_lock:
                        active_mon = monitors.get(safe_sid)
                    result = active_mon.run_awj() if active_mon is not None else _run_awj_for_session(runs_root, safe_sid)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                self._send_json(result)
                return

            self._send_json({"error": "not found"}, 404)

    srv = ThreadingHTTPServer((host, int(port)), Handler)
    server_box["port"] = srv.server_address[1]
    gateway.self_port = srv.server_address[1]
    mcp_srv.base_url = f"http://{host}:{srv.server_address[1]}"
    return srv
