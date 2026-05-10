$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "Starting DatCapital night session..." -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Missing venv activate script: .\.venv\Scripts\Activate.ps1" -ForegroundColor Red
    exit 1
}

# Build full screener nền cho sáng hôm sau
$buildCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.build_screener_snapshot --full"

# Snapshot nền market/homepage
$marketIndexCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_market_index_snapshot"
$rankingCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_market_ranking_snapshot"

# Notifications batch
$notifCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_watchlist_notifications; python -m scripts.sync_market_notifications; python -m scripts.sync_account_expiry_notifications"

# Cleanup
$cleanupCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.cleanup_notifications"

# Health check
$healthCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python .\check_system_health.py"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $buildCmd
Start-Sleep -Seconds 3

Start-Process powershell -ArgumentList "-NoExit", "-Command", $marketIndexCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $rankingCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $notifCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $cleanupCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $healthCmd

Write-Host ""
Write-Host "Started night session windows:" -ForegroundColor Green
Write-Host "1. build_screener_snapshot --full"
Write-Host "2. sync_market_index_snapshot"
Write-Host "3. sync_market_ranking_snapshot"
Write-Host "4. notifications batch"
Write-Host "5. cleanup_notifications"
Write-Host "6. check_system_health"