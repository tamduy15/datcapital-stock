$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "Starting DatCapital news session..." -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Missing venv activate script: .\.venv\Scripts\Activate.ps1" -ForegroundColor Red
    exit 1
}

# Vietstock / news feed chung: 15 phút
$recentNewsCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python -m scripts.sync_recent_articles; Start-Sleep -Seconds 900 }"

# CafeF: 30 phút
$cafefNewsCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python -m scripts.sync_cafef_articles; Start-Sleep -Seconds 1800 }"

# Enrich ảnh: 15 phút
$enrichImagesCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python -m scripts.enrich_news_images; Start-Sleep -Seconds 900 }"

# Health nhẹ cho news: 10 phút
$healthCmd = "cd '$root'; .\.venv\Scripts\Activate.ps1; while (`$true) { python .\check_system_health.py; Start-Sleep -Seconds 600 }"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $recentNewsCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $cafefNewsCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $enrichImagesCmd
Start-Sleep -Seconds 2

Start-Process powershell -ArgumentList "-NoExit", "-Command", $healthCmd

Write-Host ""
Write-Host "Started news session windows:" -ForegroundColor Green
Write-Host "1. sync_recent_articles loop (15m)"
Write-Host "2. sync_cafef_articles loop (30m)"
Write-Host "3. enrich_news_images loop (15m)"
Write-Host "4. System health loop (10m)"