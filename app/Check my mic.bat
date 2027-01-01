@echo off
title Zeta mic check
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Orion\venv\Scripts\python.exe"
"%PY%" -m pip install -q --disable-pip-version-check pycaw==20240210
"%PY%" check_mic.py
echo.
pause
