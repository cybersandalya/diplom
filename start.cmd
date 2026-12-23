@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "INFRAFLOW_LOCAL_GIT=0"
set "BUILD_ONLY="

:options
if "%~1"=="" goto run
if /i "%~1"=="--git" (
    set "INFRAFLOW_LOCAL_GIT=1"
    shift
    goto options
)
if /i "%~1"=="--build-only" (
    set "BUILD_ONLY=1"
    shift
    goto options
)
echo Usage: start.cmd [--git] [--build-only]
exit /b 2

:run
docker compose version >nul 2>&1 || goto docker_error
docker info >nul 2>&1 || goto docker_error
if defined BUILD_ONLY (
    docker compose build web
    if errorlevel 1 goto failed
    exit /b 0
)
docker compose up --build -d --wait
if errorlevel 1 goto failed
for /f "delims=" %%A in ('docker compose port web 8001') do echo InfraFlow: http://%%A/
echo Stop: docker compose down
exit /b 0

:docker_error
echo Start Docker Desktop with Linux containers and Docker Compose.
:failed
echo InfraFlow could not start. Check the errors above.
if not defined CI pause
exit /b 1
