@echo off
cd /d "%~dp0"
if not exist "%LOCALAPPDATA%\Orion\venv\Scripts\pythonw.exe" (
  echo Run Setup.bat first.
  pause
  exit /b 1
)
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*orion.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
start "" "%LOCALAPPDATA%\Orion\venv\Scripts\pythonw.exe" "%~dp0orion.py"
