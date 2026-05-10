$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "Starting DatCapital day session..." -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Missing venv activate script: .\.venv\Scripts\Activate.ps1" -ForegroundColor Red
    exit 1
}

$backendCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

$streamCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.run_app_realtime_stream"

$signalCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python -m scripts.sync_hot_signals --limit 80; Start-Sleep -Seconds 45 }"

$indexCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python -m scripts.sync_market_index_snapshot; Start-Sleep -Seconds 60 }"

$rankingCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python -m scripts.sync_market_ranking_snapshot; Start-Sleep -Seconds 180 }"

$healthCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python .\check_system_health.py; Start-Sleep -Seconds 120 }"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Sleep -Seconds 4

Start-Process powershell -ArgumentList "-NoExit", "-Command", $streamCmd
Start-Sleep -Seconds 4

Start-Process powershell -ArgumentList "-NoExit", "-Command", $signalCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $indexCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $rankingCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $healthCmd

Write-Host ""
Write-Host "Started day session windows:" -ForegroundColor Green
Write-Host "1. FastAPI backend"
Write-Host "2. Realtime stream"
Write-Host "3. Hot signals loop (45s)"
Write-Host "4. Market index snapshot loop (60s)"
Write-Host "5. Market ranking snapshot loop (180s)"
Write-Host "6. System health loop (120s)"