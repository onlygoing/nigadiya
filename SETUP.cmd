@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto fail
)
if exist "%USERPROFILE%\.local\bin\uv.exe" (
  "%USERPROFILE%\.local\bin\uv.exe" pip install --python ".venv\Scripts\python.exe" -r backend\requirements.txt
) else (
  ".venv\Scripts\python.exe" -m ensurepip --upgrade
  if errorlevel 1 goto fail
  ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
)
if errorlevel 1 goto fail
pushd frontend
call npm.cmd ci --no-audit --no-fund
if errorlevel 1 goto fail
call npm.cmd run build
if errorlevel 1 goto fail
popd
set "OLLAMA_CMD=ollama"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA_CMD=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
"%OLLAMA_CMD%" pull gemma4:e4b
if errorlevel 1 goto fail
echo Ready. Open START.cmd.
pause
exit /b 0
:fail
echo Setup failed. See the error above and CHECKLIST.md.
pause
exit /b 1
