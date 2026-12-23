@echo off
setlocal
cd /d "%~dp0"
if /i "%~1"=="--native" (
    ".venv\Scripts\python.exe" -m backend.reviewer
) else (
    docker compose exec web python -m backend.reviewer
)
if errorlevel 1 (
    pause
    exit /b 1
)
pause
