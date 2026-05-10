$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "Starting DatCapital weekend maintenance..." -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Missing venv activate script: .\.venv\Scripts\Activate.ps1" -ForegroundColor Red
    exit 1
}

# 1) Enrich company master/profile từ company_reference_cache
#    Nếu API lỗi thì script sẽ skip và giữ dữ liệu cũ
$companyCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_company_master_data"

# 2) Rebuild screener foundation full cho cuối tuần / đầu tuần mới
$buildCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.build_screener_snapshot --full"

# 3) Refresh market baseline
$marketIndexCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_market_index_snapshot"
$rankingCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_market_ranking_snapshot"

# 4) Notifications / cleanup
$notifCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.sync_watchlist_notifications; python -m scripts.sync_market_notifications; python -m scripts.sync_account_expiry_notifications"
$cleanupCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python -m scripts.cleanup_notifications"

# 5) Health check
$healthCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; python .\check_system_health.py"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $companyCmd
Start-Sleep -Seconds 3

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
Write-Host "Started weekend maintenance windows:" -ForegroundColor Green
Write-Host "1. sync_company_master_data"
Write-Host "2. build_screener_snapshot --full"
Write-Host "3. sync_market_index_snapshot"
Write-Host "4. sync_market_ranking_snapshot"
Write-Host "5. notifications batch"
Write-Host "6. cleanup_notifications"
Write-Host "7. check_system_health"
Write-Host ""
Write-Host "News jobs should run separately via run_news_session.ps1" -ForegroundColor Yellow