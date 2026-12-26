#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""awj_studio — Agent Work Judge 通用独立版（全 Agent + 全中转站透明审计软件）。

三大通用接入形态（纯 Python 标准库 + PyYAML，零额外依赖）：
  1. 通用透明 API 反向代理网关（OpenAI / Responses / Anthropic 协议 + SSE 零延迟流式透传 + 多中转站路由与掉包体检）；
  2. 标准 MCP 服务器（Model Context Protocol JSON-RPC 2.0，同时支持 stdio 本地直连与 Streamable HTTP 远程调用）；
  3. 独立桌面 / Web 伴随审计控制台（Live Monitor Studio + 中转站体检页 + 主流 Agent 一键接入向导 + 离线自包含 report.html）。
"""
from __future__ import annotations

import sys
from pathlib import Path

__version__ = "3.0.0"

REPO_ROOT = Path(__file__).resolve().parent.parent


def bootstrap_paths() -> None:
    """将仓库内的 runtime-detect/ 与 scripts/ 加入 sys.path，兼容源码运行与 pip 安装。"""
    for sub in ("runtime-detect", "scripts"):
        target = str(REPO_ROOT / sub)
        if (REPO_ROOT / sub).is_dir() and target not in sys.path:
            sys.path.insert(0, target)


bootstrap_paths()
