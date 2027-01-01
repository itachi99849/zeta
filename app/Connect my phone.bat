@echo off
title Connect my phone to Zeta
set "TS=%ProgramFiles%\Tailscale\tailscale.exe"
if not exist "%TS%" (
  echo Tailscale was not found on this PC.
  pause
  exit /b 1
)
if /i "%~1"=="off" goto off
echo Sharing Zeta with your own Tailscale devices only, not the internet...
"%TS%" serve --bg 8326
echo.
echo Open the https address above in Safari on your iPhone.
echo If it asks you to turn on HTTPS or Serve, the owner of the Tailscale network does that once.
echo To undo this later, run:  "Connect my phone.bat" off
pause
exit /b 0
:off
"%TS%" serve --https=443 off
echo Zeta is no longer shared.
pause
