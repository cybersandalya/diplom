@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "COMPOSE_PATH_SEPARATOR=;"
set "COMPOSE_FILE=compose.yaml;compose.workers.yaml;compose.monitor.yaml"
set "INFRAFLOW_LOCAL_GIT=1"

if not "%~2"=="" goto usage
if "%~1"=="" goto run
if /i "%~1"=="--git" goto run
if /i "%~1"=="--check" goto check
if /i "%~1"=="--status" goto status
if /i "%~1"=="--stop" goto stop
if /i "%~1"=="--build-only" goto build
if /i "%~1"=="--reviewer" goto reviewer
if /i "%~1"=="--admin" goto admin

:usage
echo Usage: start.cmd [--check ^| --status ^| --stop ^| --build-only ^| --reviewer ^| --admin]
exit /b 2

:run
call docker compose version >nul 2>&1 || goto docker_error
call docker info >nul 2>&1 || goto docker_error
call docker compose up --build -d --wait || goto failed
for /f "delims=" %%A in ('docker compose port web 8001') do echo InfraFlow: http://%%A/
for /f "delims=" %%A in ('docker compose port grafana 3000') do echo Grafana: http://%%A/
echo Stop: start.cmd --stop
exit /b 0

:check
docker compose config --quiet
exit /b

:status
docker compose ps -a
exit /b

:stop
docker compose down
exit /b

:build
docker compose build web
exit /b

:reviewer
docker compose exec web python -m backend.reviewer
exit /b

:admin
docker compose exec web python -m backend.reviewer --admin
exit /b

:docker_error
echo Start Docker Desktop with Linux containers and Docker Compose.
:failed
echo InfraFlow could not start. Check the errors above or run start.cmd --status.
if not defined CI pause
exit /b 1
