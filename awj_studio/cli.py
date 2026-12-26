#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cli.py — Agent Work Judge Studio 独立软件统一命令行与桌面应用启动器。

常用命令：
  awj-studio                          # 启动统一服务（代理网关 + MCP HTTP + Web 控制台）
  awj-studio serve --app              # 以无地址栏独立桌面窗口（Edge/Chrome App 模式）打开
  awj-studio serve --upstream https://your-relay.com --port 8780
  awj-studio mcp                      # 启动标准 MCP stdio 服务器（供 Claude Code / Cursor / Codex 等直连）
  awj-studio relays                   # 在终端打印各中转站诚实度与性能体检表
  awj-studio auto-judge --case ...    # 运行 AWJ 离线证据链深度核验
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import REPO_ROOT, __version__, bootstrap_paths
from .mcp_server import AWJMCPServer
from .relays import RelayRegistry, compute_relay_health
from .server import create_universal_server

bootstrap_paths()

_CORE_SUBCOMMANDS = {"prepare", "judge", "verify", "render", "ui", "auto-judge", "live-ui", "probe"}


def _default_data_dir() -> Path:
    env = os.environ.get("AWJ_STUDIO_DATA_DIR")
    if env and env.strip():
        return Path(env.strip()).expanduser()
    # 默认落盘到仓库下的 .awj-studio-data（若是打包/pip 安装环境则落盘到 ~/.awj-studio）
    if (REPO_ROOT / "awj_studio").is_dir() and os.access(REPO_ROOT, os.W_OK):
        return REPO_ROOT / ".awj-studio-data"
    return Path.home() / ".awj-studio"


def _open_desktop_window(url: str, *, app_mode: bool = True) -> None:
    """优先用本机 Edge/Chrome 的 --app 无地址栏模式打开，实现原生独立软件窗口体验；否则回退默认浏览器。"""
    if app_mode:
        browser_candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
        for exe in browser_candidates:
            if Path(exe).is_file():
                try:
                    subprocess.Popen([exe, f"--app={url}", "--window-size=1360,860"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except Exception:
                    break
    try:
        webbrowser.open(url)
    except Exception:
        pass


def cmd_serve(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir).expanduser().resolve()
    srv = create_universal_server(
        data_dir,
        host=args.host,
        port=args.port,
        default_upstream=args.upstream,
        enforce=bool(args.enforce),
    )
    actual_port = srv.server_address[1]
    base_url = f"http://{args.host}:{actual_port}"
    print("=" * 68)
    print(f"  Agent Work Judge Studio v{__version__}（全 Agent & 全中转站独立软件）")
    print("=" * 68)
    print(f"  Web 控制台        : {base_url}/")
    print(f"  OpenAI 代理入口   : {base_url}/v1")
    print(f"  Anthropic 代理入口: {base_url}/v1/messages  (或 {base_url}/relay/<id>/v1/messages)")
    print(f"  MCP HTTP 端点     : {base_url}/mcp")
    print(f"  数据与快照目录    : {data_dir}")
    print(f"  高危前置强拦截    : {'ON (严格护栏)' if args.enforce else 'OFF (伴随监测+自动脱敏)'}")
    print("=" * 68)
    print("  按 Ctrl+C 停止服务。")

    if args.app or args.open:
        threading.Timer(0.6, _open_desktop_window, args=(base_url,), kwargs={"app_mode": bool(args.app)}).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭 Agent Work Judge Studio...")
    finally:
        srv.server_close()
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir).expanduser().resolve()
    runs_root = data_dir / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)
    srv = AWJMCPServer(runs_root, data_dir=data_dir, base_url=args.studio_url)
    return srv.serve_stdio()


def cmd_relays(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir).expanduser().resolve()
    reg = RelayRegistry(data_dir)
    rows = compute_relay_health(data_dir / "runs", reg)
    print(f"{'ID':<16} {'名称':<26} {'调用':>5} {'掉包率':>8} {'Token偏差':>10} {'平均TTFT':>9}  评级")
    print("-" * 96)
    for r in rows:
        dev = f"{r['avg_token_deviation_pct']}%" if r["avg_token_deviation_pct"] is not None else "—"
        ttft = f"{r['avg_ttft_ms']}ms" if r["avg_ttft_ms"] is not None else "—"
        print(f"{r['relay_id']:<16} {r['name'][:24]:<26} {r['total_calls']:>5} {str(r['model_mismatch_rate_pct'])+'%':>8} {dev:>10} {ttft:>9}  {r['honesty_grade']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # 兼容直接透传核心离线审计命令（awj-studio auto-judge / prepare / judge / verify ...）
    if raw_argv and raw_argv[0] in _CORE_SUBCOMMANDS:
        import cli as core_cli  # noqa: E402
        return core_cli.main(raw_argv)

    parser = argparse.ArgumentParser(
        prog="awj-studio",
        description="Agent Work Judge Studio — 兼容任意 AI Agent 与中转站的独立伴随审计软件",
    )
    parser.add_argument("--version", action="version", version=f"agent-work-judge-studio {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="启动统一独立服务（代理网关 + MCP HTTP + Studio Web 控制台）")
    p_serve.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    p_serve.add_argument("--port", type=int, default=8780, help="监听端口（默认 8780）")
    p_serve.add_argument("--upstream", default=None, help="可选：默认上游中转站地址（如 https://api.deepseek.com）")
    p_serve.add_argument("--data-dir", default=str(_default_data_dir()), help="数据与录制快照目录")
    p_serve.add_argument("--enforce", action="store_true", help="开启高危命令/凭据执行前强拦截")
    p_serve.add_argument("--open", action="store_true", help="启动后自动用默认浏览器打开控制台")
    p_serve.add_argument("--app", action="store_true", help="启动后以无地址栏独立桌面窗口打开")

    p_mcp = sub.add_parser("mcp", help="以标准 MCP stdio 模式运行（供 Claude Code / Cursor / Codex 等直连）")
    p_mcp.add_argument("--data-dir", default=str(_default_data_dir()), help="数据与录制快照目录")
    p_mcp.add_argument("--studio-url", default="http://127.0.0.1:8780", help="配套 Studio 控制台 URL（用于生成报告链接）")

    p_rel = sub.add_parser("relays", help="查看中转站诚实度与性能体检表")
    p_rel.add_argument("--data-dir", default=str(_default_data_dir()), help="数据目录")

    # 无子命令时默认直接执行 serve
    if not raw_argv or raw_argv[0].startswith("-"):
        if "--version" not in raw_argv and "-h" not in raw_argv and "--help" not in raw_argv:
            raw_argv = ["serve"] + raw_argv

    args = parser.parse_args(raw_argv)
    if args.command == "serve":
        return cmd_serve(args)
    if args.command == "mcp":
        return cmd_mcp(args)
    if args.command == "relays":
        return cmd_relays(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
