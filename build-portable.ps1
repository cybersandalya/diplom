# Запуск из корня проекта после сборки frontend.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path 'frontend/dist/index.html')) {throw 'Build frontend first'}
$python = '.venv\Scripts\python.exe'
& $python -m PyInstaller --noconfirm --clean --onedir --name InfraFlow --noupx --log-level WARN `
    --paths . --paths scheduling/src --add-data 'frontend/dist:frontend/dist' `
    --add-data 'alembic.ini:.' --add-data 'backend/migrations/env.py:backend/migrations' `
    --add-data 'backend/migrations/versions/*.py:backend/migrations/versions' `
    --copy-metadata email-validator --hidden-import sqlalchemy.dialects.sqlite `
    --exclude-module pytest --exclude-module psycopg --exclude-module psycopg_binary `
    backend/portable.py
if ($LASTEXITCODE -ne 0) {throw 'Build failed'}
Copy-Item -LiteralPath 'docs/demo.md','docs/laptop.md' -Destination 'dist/InfraFlow'
Compress-Archive -LiteralPath 'dist/InfraFlow' -DestinationPath 'dist/InfraFlow-win-x64.zip' -Force
Get-FileHash -LiteralPath 'dist/InfraFlow-win-x64.zip'
