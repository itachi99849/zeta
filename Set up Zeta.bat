@echo off
rem Copies Zeta into your own programs folder, then starts his setup. No admin rights needed.
title Set up Zeta
set "TO=%LOCALAPPDATA%\Programs\Zeta"
if not exist "%~dp0app\orion.py" goto notextracted
echo This puts Zeta in %TO%
echo Setup then downloads Python, his hearing, his voice and, if you choose, an AI brain.
echo To stop now, close this window.
pause
xcopy "%~dp0app" "%TO%" /e /i /y /q
if not "%errorlevel%"=="0" goto failed
call "%TO%\Finish setup.bat"
exit /b
:notextracted
echo Zeta's files are missing. Right-click the zip, choose Extract All, then open this file in the new folder.
pause
exit /b 1
:failed
echo Zeta's files could not be copied. Close Zeta if he is open, then try again.
pause
exit /b 1
