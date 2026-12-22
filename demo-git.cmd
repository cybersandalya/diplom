@echo off
setlocal
cd /d "%~dp0"
if not defined INFRAFLOW_HOME set "INFRAFLOW_HOME=%USERPROFILE%\.infraflow"
if not defined INFRAFLOW_DATABASE_URL if exist "%INFRAFLOW_HOME%\postgres.json" (
  ".venv\Scripts\python.exe" -m backend.bootstrap
  if errorlevel 1 (
    echo Check Docker Desktop or use demo-offline-git.cmd with a separate SQLite database.
    pause
    exit /b 1
  )
)
set "INFRAFLOW_LOCAL_GIT=1"
call "%~dp0demo.cmd"
