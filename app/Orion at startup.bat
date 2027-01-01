@echo off
title Orion startup
set "ORION_DIR=%~dp0"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LINK1=%STARTUP%\Orion.lnk"
set "LINK2=%STARTUP%\LM Studio for Orion.lnk"
set "LMEXE=%LOCALAPPDATA%\Programs\LM Studio\LM Studio.exe"
if not exist "%LINK1%" goto turnon
del "%LINK1%"
if exist "%LINK2%" del "%LINK2%"
echo OFF: Orion and LM Studio will no longer open when you sign in.
goto done
:turnon
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut($env:LINK1); $s.TargetPath=$env:LOCALAPPDATA+'\Orion\venv\Scripts\pythonw.exe'; $s.Arguments=[char]34+$env:ORION_DIR+'orion.py'+[char]34; $s.WorkingDirectory=$env:ORION_DIR; $s.Save(); if (Test-Path $env:LMEXE) { $s=$w.CreateShortcut($env:LINK2); $s.TargetPath=$env:LMEXE; $s.WindowStyle=7; $s.Save() }"
if exist "%LINK1%" (echo ON: Orion will open when you sign in.) else (echo Orion's shortcut was not made.)
if exist "%LINK2%" (echo ON: LM Studio will open when you sign in.) else (echo LM Studio's shortcut was not made.)
:done
echo.
echo Run this file again to switch it back.
pause
