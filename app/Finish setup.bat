@echo off
title Setting up Zeta
cd /d "%~dp0"
set "ORION_DIR=%~dp0"
set "ENVDIR=%LOCALAPPDATA%\Orion\venv"
set "VPY=%ENVDIR%\Scripts\python.exe"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set "LMS=%USERPROFILE%\.lmstudio\bin\lms.exe"
set "LMAPP=%LOCALAPPDATA%\Programs\LM Studio\LM Studio.exe"

echo [1 of 5] Python
if exist "%VPY%" goto packages
if exist "%PY%" goto makeenv
echo Zeta needs Python 3.12, which is free. Installing it...
winget install --id Python.Python.3.12 -e --source winget --scope user
if not exist "%PY%" goto nopython
:makeenv
"%PY%" -m venv "%ENVDIR%"
if not "%errorlevel%"=="0" goto failed
:packages
"%VPY%" pick_password.py
if not "%errorlevel%"=="0" goto failed
echo.
echo [2 of 5] Zeta's parts and hearing
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt kokoro-onnx==0.7.0
if not "%errorlevel%"=="0" goto failed
"%VPY%" -c "from faster_whisper import WhisperModel; WhisperModel('base.en', device='cpu', compute_type='int8')"
if not "%errorlevel%"=="0" goto failed
echo.
echo [3 of 5] His voice, about 350 MB
"%VPY%" get_voice.py
if not "%errorlevel%"=="0" echo The voice did not download. Zeta will use the Windows voice for now.
echo.
echo [4 of 5] His brain
echo Zeta thinks with a free AI that runs on this PC, using an app called LM Studio.
echo   1  Small brain, about 3.3 GB: for most PCs
echo   2  Big brain, about 7.5 GB: for gaming PCs with at least 8 GB of graphics memory
echo   3  Skip: commands, timers and modes still work, but he can't answer questions
choice /c 123 /n /m "Press 1, 2 or 3: "
if errorlevel 3 goto shortcuts
if errorlevel 2 (set "MODEL=google/gemma-4-12b") else (set "MODEL=qwen/qwen3.5-4b")
if exist "%LMS%" goto model
if not exist "%LMAPP%" winget install --id ElementLabs.LMStudio -e --source winget
if not exist "%LMAPP%" goto nobrain
echo Opening LM Studio for the first time. You can leave its window alone.
start "" "%LMAPP%"
for /l %%i in (1,1,40) do if not exist "%LMS%" timeout /t 3 /nobreak >nul
if not exist "%LMS%" goto nobrain
:model
"%LMS%" get %MODEL% --yes
if not "%errorlevel%"=="0" goto nobrain
"%LMS%" server start
goto shortcuts
:nobrain
echo His brain is not ready yet. Open LM Studio, download any chat model there, then start Zeta again.
:shortcuts
echo.
echo [5 of 5] Shortcuts
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; foreach($d in [Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs')){ $s=$w.CreateShortcut((Join-Path $d 'Zeta.lnk')); $s.TargetPath=$env:LOCALAPPDATA+'\Orion\venv\Scripts\pythonw.exe'; $s.Arguments=[char]34+$env:ORION_DIR+'orion.py'+[char]34; $s.WorkingDirectory=$env:ORION_DIR; $s.IconLocation=$env:ORION_DIR+'zeta.ico'; $s.Save() }"
echo.
echo All done! Zeta is starting. Hold Right Ctrl to talk to him.
call "%~dp0Start Orion.bat"
timeout /t 6 >nul
exit /b 0
:nopython
echo Python 3.12 did not install. Get it from python.org, then run Finish setup.bat in this folder:
echo %~dp0
pause
exit /b 1
:failed
echo.
echo Setup stopped because of the error above. To try again, run Finish setup.bat in this folder:
echo %~dp0
pause
exit /b 1
