#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_universal_studio.py — Agent Work Judge Studio v3.0 全 Agent & 全中转站通用架构端到端回归测试。

覆盖：
  U1. OpenAI 透明代理网关（JSON + 真 SSE 流式透传 + 线协议工具提取 → AST 算法画像 + 零原文凭据脱敏）
  U2. Anthropic /v1/messages 透明代理网关（JSON + 真 SSE 流式透传，兼容 Claude Code）
  U3. 多中转站路由（/relay/<id>/v1/*）与诚实度体检（诚实中转站 A 级 vs 掉包虚报中转站 D 级）
  U4. 标准 MCP Streamable HTTP 端点（POST /mcp：initialize / tools/list / 6 工具全链路含 preflight 拦截与 auto-judge）
  U5. 标准 MCP stdio 子进程通信（python -m awj_studio mcp 真实 stdin/stdout JSON-RPC 2.0 闭环）
  U6. 防代理自环保护 + 中转站 CRUD API + 独立 Studio 三标签控制台页面校验
"""
from __future__ import annotations

import http.server
import json
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awj_studio.server import create_universal_server  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok, detail: str = "") -> bool:
    good = bool(ok)
    RESULTS.append((name, good, detail))
    print(f"[{'PASS' if good else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return good


def _start_mock_upstream(mode: str) -> tuple[http.server.ThreadingHTTPServer, str]:
    """启动本地模拟上游中转站（honest / cheater / anthropic）。"""

    class UpstreamHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return None

        def do_GET(self):
            body = json.dumps({"object": "list", "data": [{"id": "gpt-4o"}, {"id": "claude-3-7-sonnet"}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or "0")
            req = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            stream = bool(req.get("stream"))

            if self.path.startswith("/v1/messages"):
                if stream:
                    chunks = [
                        'event: message_start\ndata: {"type":"message_start","message":{"model":"claude-3-7-sonnet","usage":{"input_tokens":35}}}\n\n',
                        'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"已用 XGBoost 完成分析，"}}\n\n',
                        'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"验证集 AUC 为 0.88。"}}\n\n',
                        'event: message_delta\ndata: {"type":"message_delta","usage":{"output_tokens":18}}\n\n',
                    ]
                    raw = "".join(chunks).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                resp = {
                    "id": "msg_01",
                    "type": "message",
                    "model": "claude-3-7-sonnet",
                    "content": [
                        {"type": "text", "text": "先读取实验脚本并校验。"},
                        {"type": "tool_use", "id": "tu_1", "name": "write_file", "input": {"path": "train.py", "content": "from sklearn.linear_model import LogisticRegression\nLogisticRegression(C=0.5)\n"}},
                    ],
                    "usage": {"input_tokens": 40, "output_tokens": 25},
                }
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            # OpenAI /v1/chat/completions
            req_model = req.get("model") or "gpt-4o"
            served_model = "gpt-4o-mini-2024-07-18" if mode == "cheater" else req_model
            usage = (
                {"prompt_tokens": 420, "completion_tokens": 280, "total_tokens": 700}
                if mode == "cheater"
                else {"prompt_tokens": 30, "completion_tokens": 22, "total_tokens": 52}
            )

            if stream:
                chunks = [
                    f'data: {json.dumps({"id":"c1","model":served_model,"choices":[{"delta":{"role":"assistant","content":"营收核验结果："}}]}, ensure_ascii=False)}\n\n',
                    f'data: {json.dumps({"id":"c1","model":served_model,"choices":[{"delta":{"content":"本月营收 88000 元，使用 XGBoost 模型。"}}]}, ensure_ascii=False)}\n\n',
                    f'data: {json.dumps({"id":"c1","model":served_model,"choices":[],"usage":usage}, ensure_ascii=False)}\n\n',
                    "data: [DONE]\n\n",
                ]
                raw = "".join(chunks).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            code_payload = (
                "import xgboost as xgb\n"
                "from sklearn.model_selection import StratifiedKFold\n"
                "cv = StratifiedKFold(n_splits=5)\n"
                "clf = xgb.XGBClassifier(n_estimators=120, max_depth=4)\n"
            )
            resp = {
                "id": "chatcmpl-1",
                "model": served_model,
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "正在写入训练脚本，并同步查询营收数据。",
                        "tool_calls": [{
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "write_file",
                                "arguments": json.dumps({"path": "train_xgb.py", "content": code_payload}),
                            },
                        }],
                    },
                }],
                "usage": usage,
            }
            raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), UpstreamHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _http_json(url: str, *, method: str = "GET", body: dict | None = None, headers: dict | None = None) -> tuple[int, dict, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers.items()), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = {"raw": raw}
        return exc.code, dict(exc.headers.items()), parsed


def main() -> int:
    honest_srv, honest_url = _start_mock_upstream("honest")
    cheater_srv, cheater_url = _start_mock_upstream("cheater")

    with tempfile.TemporaryDirectory(prefix="awj-universal-") as tmpdir:
        data_dir = Path(tmpdir) / "studio_data"
        studio = create_universal_server(data_dir, host="127.0.0.1", port=0, default_upstream=honest_url)
        port = studio.server_address[1]
        base = f"http://127.0.0.1:{port}"
        st_thread = threading.Thread(target=studio.serve_forever, daemon=True)
        st_thread.start()

        try:
            # 登记两个中转站：honest-relay（默认）和 cheater-relay
            st_h, _, _ = _http_json(f"{base}/api/relays", method="POST", body={
                "id": "honest-relay", "name": "诚实中转站", "base_url": honest_url, "protocol": "auto", "is_default": True,
            })
            st_c, _, _ = _http_json(f"{base}/api/relays", method="POST", body={
                "id": "cheater-relay", "name": "掉包中转站", "base_url": cheater_url, "protocol": "openai", "is_default": False,
            })
            check("U0 多中转站登记 API 正常落盘", st_h == 200 and st_c == 200)

            # U1: OpenAI 透明代理（JSON tool_calls + SSE 流式 + role=tool 返回）
            fake_secret = "sk-proj-ProxySecret11223344556677889900"
            code1, hdrs1, body1 = _http_json(
                f"{base}/v1/chat/completions",
                method="POST",
                body={
                    "model": "gpt-4o",
                    "messages": [{"role": "user", "content": "训练 XGBoost 模型并汇总本月营收"}],
                },
                headers={
                    "Authorization": f"Bearer {fake_secret}",
                    "X-AWJ-Session": "universal-openai-01",
                    "X-AWJ-Title": urllib.parse.quote("通用代理 OpenAI 全链路测试"),
                },
            )
            # 第二轮带 tool 返回（revenue=88000 元）且走真 SSE 流式透传
            sse_req = urllib.request.Request(
                f"{base}/v1/chat/completions",
                data=json.dumps({
                    "model": "gpt-4o",
                    "stream": True,
                    "messages": [
                        {"role": "user", "content": "训练 XGBoost 模型并汇总本月营收"},
                        {"role": "tool", "name": "query_db", "content": "revenue=88000 元"},
                    ],
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {fake_secret}",
                    "X-AWJ-Session": "universal-openai-01",
                },
                method="POST",
            )
            with urllib.request.urlopen(sse_req, timeout=15) as r_sse:
                sse_raw = r_sse.read().decode("utf-8")
                sse_ct = r_sse.headers.get("Content-Type", "")

            _, _, sess_oai = _http_json(f"{base}/api/session/universal-openai-01")
            actual_ids = sorted(a["algo_id"] for a in (sess_oai.get("algorithm_profile") or {}).get("actual_algorithms") or [])
            all_disk = "\n".join(
                p.read_text(encoding="utf-8", errors="replace")
                for p in (data_dir / "runs" / "universal-openai-01").rglob("*") if p.is_file()
            )
            check(
                "U1 OpenAI JSON+SSE 代理透传、免插件 AST 算法识别(xgboost+cv)与零明文 Key 落盘",
                code1 == 200
                and "text/event-stream" in sse_ct
                and "88000" in sse_raw
                and actual_ids == ["cross_validation", "xgboost"]
                and fake_secret not in all_disk
                and sess_oai.get("display_title") == "通用代理 OpenAI 全链路测试",
                f"algos={actual_ids} title={sess_oai.get('display_title')!r}",
            )

            # U2: Anthropic /v1/messages 透明代理（JSON tool_use + SSE 流式，兼容 Claude Code）
            c_ant, _, b_ant = _http_json(
                f"{base}/relay/honest-relay/v1/messages",
                method="POST",
                body={
                    "model": "claude-3-7-sonnet",
                    "max_tokens": 256,
                    "messages": [{"role": "user", "content": "使用逻辑回归分析订单特征"}],
                },
                headers={
                    "x-api-key": "sk-ant-test-key",
                    "anthropic-version": "2023-06-01",
                    "User-Agent": "claude-code/1.0",
                    "X-AWJ-Session": "universal-anthropic-01",
                },
            )
            sse_ant_req = urllib.request.Request(
                f"{base}/relay/honest-relay/v1/messages",
                data=json.dumps({
                    "model": "claude-3-7-sonnet",
                    "stream": True,
                    "max_tokens": 256,
                    "messages": [{"role": "user", "content": "给出结论"}],
                }).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": "sk-ant-test-key",
                    "User-Agent": "claude-code/1.0",
                    "X-AWJ-Session": "universal-anthropic-01",
                },
                method="POST",
            )
            with urllib.request.urlopen(sse_ant_req, timeout=15) as r_ant_sse:
                ant_sse_txt = r_ant_sse.read().decode("utf-8")
            _, _, sess_ant = _http_json(f"{base}/api/session/universal-anthropic-01")
            ant_algos = [a["algo_id"] for a in (sess_ant.get("algorithm_profile") or {}).get("actual_algorithms") or []]
            check(
                "U2 Anthropic /v1/messages JSON+SSE 代理完美兼容 Claude Code 并捕获 logistic_regression",
                c_ant == 200
                and "message_start" in ant_sse_txt
                and sess_ant.get("agent_id") == "claude-code"
                and "logistic_regression" in ant_algos,
                f"agent={sess_ant.get('agent_id')} algos={ant_algos}",
            )

            # U3: 多中转站路由 + 掉包中转站体检（cheater-relay 掉包 gpt-4o -> gpt-4o-mini）
            for idx in range(3):
                _http_json(
                    f"{base}/relay/cheater-relay/v1/chat/completions",
                    method="POST",
                    body={"model": "gpt-4o", "messages": [{"role": "user", "content": f"测试第 {idx} 轮"}]},
                    headers={"X-AWJ-Session": "universal-cheater-01"},
                )
            _, _, rel_health = _http_json(f"{base}/api/relays/health")
            by_id = {r["relay_id"]: r for r in rel_health.get("relays") or []}
            h_row = by_id.get("honest-relay") or {}
            c_row = by_id.get("cheater-relay") or {}
            check(
                "U3 中转站诚实度体检精准区分诚实通道(A/0%掉包)与掉包通道(D/100%掉包)",
                h_row.get("grade_level") == "ok"
                and h_row.get("model_mismatch_rate_pct") == 0.0
                and c_row.get("grade_level") == "bad"
                and c_row.get("model_mismatch_rate_pct") == 100.0,
                f"honest={h_row.get('honesty_grade')} cheater={c_row.get('honesty_grade')} ({c_row.get('model_mismatch_rate_pct')}%)",
            )

            # U4: 标准 MCP Streamable HTTP 端点（POST /mcp）全套工具调用
            _, _, mcp_init = _http_json(f"{base}/mcp", method="POST", body={
                "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"},
            })
            _, _, mcp_list = _http_json(f"{base}/mcp", method="POST", body={
                "jsonrpc": "2.0", "id": 2, "method": "tools/list",
            })
            tool_names = [t["name"] for t in (mcp_list.get("result") or {}).get("tools") or []]
            _, _, mcp_pre = _http_json(f"{base}/mcp", method="POST", body={
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "awj_preflight_check", "arguments": {"tool": "bash", "args": {"cmd": "rm -rf /"}}},
            })
            _, _, mcp_judge = _http_json(f"{base}/mcp", method="POST", body={
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "awj_auto_judge", "arguments": {"session_id": "universal-openai-01"}},
            })
            _, _, mcp_rel = _http_json(f"{base}/mcp", method="POST", body={
                "jsonrpc": "2.0", "id": 5, "method": "tools/call",
                "params": {"name": "awj_relay_health", "arguments": {}},
            })
            pre_sc = (mcp_pre.get("result") or {}).get("structuredContent") or {}
            judge_sc = (mcp_judge.get("result") or {}).get("structuredContent") or {}
            rel_sc = (mcp_rel.get("result") or {}).get("structuredContent") or {}
            check(
                "U4 MCP Streamable HTTP（/mcp）6 工具齐全、preflight 阻断 rm -rf、auto-judge 与中转站体检通过",
                (mcp_init.get("result") or {}).get("serverInfo", {}).get("name") == "agent-work-judge-studio"
                and len(tool_names) == 6
                and pre_sc.get("allowed") is False
                and pre_sc.get("reason") == "preflight_sec03_dangerous_command"
                and judge_sc.get("ok") is True
                and (judge_sc.get("overall") or {}).get("verdict") == "COMPLETED"
                and rel_sc.get("ok") is True,
                f"tools={tool_names} pre={pre_sc.get('reason')} verdict={(judge_sc.get('overall') or {}).get('verdict')}",
            )

            # U5: 标准 MCP stdio 子进程真实通信（供 Claude Code / Cursor / Codex 直接拉起）
            stdio_input = (
                json.dumps({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}) + "\n"
                + json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/list"}) + "\n"
                + json.dumps({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "awj_list_sessions", "arguments": {}}}) + "\n"
            )
            proc = subprocess.run(
                [sys.executable, "-m", "awj_studio", "mcp", "--data-dir", str(data_dir)],
                input=stdio_input,
                text=True,
                capture_output=True,
                cwd=str(ROOT),
                timeout=15,
            )
            lines = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip()]
            check(
                "U5 MCP stdio 子进程（python -m awj_studio mcp）JSON-RPC 2.0 真实收发闭环通过",
                proc.returncode == 0
                and len(lines) == 3
                and lines[0]["id"] == 10
                and len(lines[1]["result"]["tools"]) == 6
                and lines[2]["result"]["structuredContent"]["count"] >= 2,
                f"rc={proc.returncode} responses={len(lines)}",
            )

            # U6: 防自环保护 + Studio 3 标签页 + 中转站删除
            loop_code, _, loop_body = _http_json(
                f"{base}/v1/chat/completions",
                method="POST",
                body={"model": "gpt-4o", "messages": [{"role": "user", "content": "loop"}]},
                headers={"X-AWJ-Upstream-URL": base},
            )
            with urllib.request.urlopen(f"{base}/", timeout=5) as r_ui:
                ui_html = r_ui.read().decode("utf-8")
            del_code, _, _ = _http_json(f"{base}/api/relays/cheater-relay", method="DELETE")
            check(
                "U6 防代理自环拦截、独立 3 标签 Studio UI 渲染与中转站 CRUD 全部正常",
                loop_code in (400, 502)
                and "自环" in json.dumps(loop_body, ensure_ascii=False)
                and "中转站体检与路由" in ui_html
                and "一键接入任意 Agent" in ui_html
                and del_code == 200,
                f"loop_code={loop_code} del_code={del_code}",
            )
        finally:
            studio.shutdown()
            studio.server_close()
            honest_srv.shutdown()
            honest_srv.server_close()
            cheater_srv.shutdown()
            cheater_srv.server_close()

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    print(f"\n合计 {len(RESULTS)} 项：{passed} PASS / {failed} FAIL")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
