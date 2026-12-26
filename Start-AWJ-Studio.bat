@echo off
chcp 65001 >nul
title Agent Work Judge Studio (Standalone)
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel%==0 (
    python -m awj_studio serve --app %*
    goto :eof
)

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m awj_studio serve --app %*
    goto :eof
)

echo [ERROR] 未检测到 Python 3，请先安装 Python 3.10+ 并勾选 Add Python to PATH。
pause
