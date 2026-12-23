@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call start.cmd --git
exit /b %errorlevel%
