@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "frontend\dist\index.html" goto setup
echo InfraFlow: http://127.0.0.1:8001
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
if errorlevel 1 pause
exit /b
:setup
echo Follow the setup instructions in README.md first.
pause
exit /b 1
