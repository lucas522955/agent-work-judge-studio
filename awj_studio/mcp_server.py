#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mcp_server.py — 标准 Model Context Protocol (MCP) 零依赖服务器（支持 stdio 与 Streamable HTTP）。

让任意外部 Agent（Claude Code、Cursor、Windsurf、Cline、Codex、Gemini CLI、LangGraph、OpenClaw 等）
均可通过标准 MCP 协议直接调用 Agent Work Judge 的实时审计、算法画像、安全前置闸门、中转站体检与证据链核验能力。

支持两种传输形态：
  1. `awj-studio mcp`（stdio JSON-RPC 2.0，供本地桌面/IDE Agent 零配置直连）；
  2. `POST /mcp`（Streamable HTTP JSON-RPC 2.0，挂载在统一 Studio 服务上，供远程/多智能体框架调用）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import __version__, bootstrap_paths
from .relays import RelayRegistry, compute_relay_health

bootstrap_paths()
from rtdetect.live import AgentMonitor  # noqa: E402
from rtdetect.live_ui import _read_session_state, _run_awj_for_session, _scan_sessions  # noqa: E402

SUPPORTED_PROTOCOLS = ("2025-03-26", "2024-11-05")

MCP_TOOLS: list[dict] = [
    {
        "name": "awj_list_sessions",
        "description": "列出当前监测到的 Agent 会话（含人类可读标题、主对话/后台分类、告警数与深度审计结论）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_subagents": {
                    "type": "boolean",
                    "description": "是否包含后台子任务（默认 false，仅列主对话）",
                },
                "limit": {
                    "type": "integer",
                    "description": "最多返回条数（默认 20）",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "awj_session_status",
        "description": "查询指定会话（省略时自动定位最新主对话）的实时安全告警、Token 消耗、SPRT/CUSUM 漂移与护栏状态。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "目标会话 ID（留空自动选择最近活跃主对话）"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "awj_algorithm_profile",
        "description": "获取会话的 AST 算法与超参数画像、工程风险诊断（数据泄露/捷径基线）及回复声称 vs 实跑一致性核验。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "目标会话 ID（留空自动选择最近活跃主对话）"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "awj_auto_judge",
        "description": "一键运行 AWJ Neuro-Symbolic 证据链深度核验（通过 H1~H13 硬校验），识别疑似编造数值/引用并生成离线自包含 report.html。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "目标会话 ID（留空自动选择最近活跃主对话）"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "awj_preflight_check",
        "description": "在执行高危终端命令或外发请求前调用的同步安全闸门（检测 SEC-02 凭据泄露、SEC-03 高危破坏命令、SEC-04 敏感外泄链）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "description": "拟执行的工具名（如 bash / pwsh / http_post / write）"},
                "args": {"type": "object", "description": "拟传入该工具的参数对象"},
                "session_id": {"type": "string", "description": "会话 ID（可选，默认 mcp-preflight）"},
            },
            "required": ["tool"],
            "additionalProperties": False,
        },
    },
    {
        "name": "awj_relay_health",
        "description": "查看所有已配置或已观测到的 API 中转站/上游服务体检报告（模型掉包率、Token 计量偏差、TTFT 延迟、SPRT/CUSUM 漂移与诚实度评级）。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]


class AWJMCPServer:
    """无状态协议处理器：同一份工具实现同时服务 stdio 与 HTTP /mcp 端点。"""

    def __init__(
        self,
        runs_root: str | Path,
        *,
        data_dir: str | Path | None = None,
        base_url: str = "http://127.0.0.1:8780",
        registry: RelayRegistry | None = None,
    ) -> None:
        self.runs_root = Path(runs_root)
        self.data_dir = Path(data_dir) if data_dir else self.runs_root.parent
        self.base_url = base_url.rstrip("/")
        self.registry = registry or RelayRegistry(self.data_dir)

    def _resolve_session_id(self, explicit: str | None) -> str | None:
        if explicit and str(explicit).strip():
            return str(explicit).strip()
        sessions = _scan_sessions(self.runs_root)
        if not sessions:
            return None
        primary = next((s for s in sessions if s.get("session_kind") != "subagent"), None)
        return (primary or sessions[0]).get("session_id")

    def call_tool(self, name: str, arguments: dict | None = None) -> tuple[dict, bool]:
        args = arguments if isinstance(arguments, dict) else {}
        try:
            if name == "awj_list_sessions":
                include_sub = bool(args.get("include_subagents", False))
                limit = max(1, min(100, int(args.get("limit", 20))))
                items = _scan_sessions(self.runs_root)
                if not include_sub:
                    prim = [s for s in items if s.get("session_kind") != "subagent"]
                    items = prim if prim else items
                return {"ok": True, "count": len(items[:limit]), "sessions": items[:limit]}, False

            if name == "awj_session_status":
                sid = self._resolve_session_id(args.get("session_id"))
                if not sid:
                    return {"ok": False, "error": "当前暂无可审计的会话记录。"}, True
                st = _read_session_state(self.runs_root, sid)
                if st is None:
                    return {"ok": False, "error": f"未找到会话：{sid}"}, True
                return {
                    "ok": True,
                    "session_id": sid,
                    "display_title": st.get("display_title"),
                    "status": st.get("status"),
                    "metrics": st.get("metrics"),
                    "guard_state": st.get("guard_state"),
                    "statistical_monitor": st.get("statistical_monitor"),
                    "alerts": [
                        {"rule_id": e.get("rule_id"), "level": e.get("level"), "action": e.get("action_taken"), "evidence": e.get("evidence")}
                        for e in (st.get("events") or [])
                    ],
                }, False

            if name == "awj_algorithm_profile":
                sid = self._resolve_session_id(args.get("session_id"))
                if not sid:
                    return {"ok": False, "error": "当前暂无可分析的会话记录。"}, True
                st = _read_session_state(self.runs_root, sid)
                if st is None:
                    return {"ok": False, "error": f"未找到会话：{sid}"}, True
                return {
                    "ok": True,
                    "session_id": sid,
                    "display_title": st.get("display_title"),
                    "algorithm_profile": st.get("algorithm_profile") or {},
                }, False

            if name == "awj_auto_judge":
                sid = self._resolve_session_id(args.get("session_id"))
                if not sid:
                    return {"ok": False, "error": "当前暂无可审计的会话记录。"}, True
                res = _run_awj_for_session(self.runs_root, sid)
                return {
                    "ok": bool(res.get("ok")),
                    "session_id": sid,
                    "rounds": res.get("rounds"),
                    "overall": res.get("overall") or {},
                    "report_html": res.get("report_html"),
                    "report_url": f"{self.base_url}/api/session/{sid}/report.html",
                    "errors": res.get("errors") or [],
                }, not bool(res.get("ok"))

            if name == "awj_preflight_check":
                tool = str(args.get("tool") or "").strip()
                if not tool:
                    return {"ok": False, "error": "缺少必填参数 tool"}, True
                sid = str(args.get("session_id") or "mcp-preflight").strip()
                tool_args = args.get("args") if isinstance(args.get("args"), dict) else {}
                mon = AgentMonitor(sid, agent_id="mcp-client", root=self.runs_root, enforce=True)
                verdict = mon.preflight_tool(tool, tool_args)
                return {
                    "ok": True,
                    "allowed": bool(verdict.allowed),
                    "reason": verdict.reason,
                    "retry_after_ms": verdict.retry_after_ms,
                }, False

            if name == "awj_relay_health":
                relays = compute_relay_health(self.runs_root, self.registry)
                return {"ok": True, "relays": relays}, False

            return {"ok": False, "error": f"未知工具：{name}"}, True
        except Exception as exc:
            return {"ok": False, "error": str(exc)}, True

    def handle_jsonrpc(self, msg: dict) -> dict | None:
        """处理单条 MCP JSON-RPC 2.0 消息；通知类消息返回 None。"""
        if not isinstance(msg, dict):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        req_id = msg.get("id")
        method = str(msg.get("method") or "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        # 通知（无 id）无需回包
        if req_id is None and method.startswith("notifications/"):
            return None

        if method == "initialize":
            client_proto = str(params.get("protocolVersion") or "")
            proto = client_proto if client_proto in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "agent-work-judge-studio", "version": __version__},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

        if method == "tools/call":
            tname = str(params.get("name") or "")
            targs = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            payload, is_err = self.call_tool(tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "structuredContent": payload,
                    "isError": is_err,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_stdio(self) -> int:
        """标准 MCP stdio 主循环（每行一个 JSON-RPC 2.0 请求）。"""
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            else:
                resp = self.handle_jsonrpc(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        return 0
