@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" goto launch

echo [InfraFlow] Preparing Python environment...
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
    goto launch
)
python -c "import sys; sys.exit(sys.version_info < (3,12))" >nul 2>&1
if not errorlevel 1 (
    python -m venv .venv
    if errorlevel 1 goto failed
    goto launch
)
py -3 -c "import sys; sys.exit(sys.version_info < (3,12))" >nul 2>&1
if errorlevel 1 (
    echo Install Python 3.12 with the Python launcher or add Python to PATH.
    goto failed
)
py -3 -m venv .venv
if errorlevel 1 goto failed

:launch
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m backend.start %*
if not errorlevel 1 exit /b 0

:failed
echo [InfraFlow] Startup failed. See the error above.
if not defined CI pause
exit /b 1
