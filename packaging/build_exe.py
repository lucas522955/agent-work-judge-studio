#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_exe.py — 可选：使用 PyInstaller 将 Agent Work Judge Studio 打包为独立可执行软件。

用法：
    pip install pyinstaller
    python packaging/build_exe.py
产出：
    dist/AWJ-Studio/AWJ-Studio.exe（无需目标机器预装 Python 即可双击运行）
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--name",
        "AWJ-Studio",
        "--add-data",
        f"{ROOT / 'scripts'}{sep}scripts",
        "--add-data",
        f"{ROOT / 'runtime-detect'}{sep}runtime-detect",
        "--add-data",
        f"{ROOT / 'design'}{sep}design",
        str(ROOT / "awj_studio" / "__main__.py"),
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
