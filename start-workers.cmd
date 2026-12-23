@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "COMPOSE_PATH_SEPARATOR=;"
set "COMPOSE_FILE=compose.yaml;compose.workers.yaml;compose.monitor.yaml"
if /i "%~1"=="--check" (
    docker compose config --quiet
    exit /b
)
if /i "%~1"=="--stop" (
    docker compose down
    exit /b
)
if not defined INFRAFLOW_GRAFANA_PORT set "INFRAFLOW_GRAFANA_PORT=3000"
call start.cmd %*
if errorlevel 1 exit /b 1
if /i "%~1"=="--build-only" exit /b 0
echo Dashboard: http://127.0.0.1:%INFRAFLOW_GRAFANA_PORT%/
echo Stop all services: start-workers.cmd --stop
