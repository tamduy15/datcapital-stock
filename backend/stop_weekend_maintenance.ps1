$ErrorActionPreference = "SilentlyContinue"

Write-Host "Stopping DatCapital weekend maintenance..." -ForegroundColor Cyan

$targets = @(
    "scripts.build_screener_snapshot",
    "scripts.sync_market_index_snapshot",
    "scripts.sync_market_ranking_snapshot",
    "scripts.sync_watchlist_notifications",
    "scripts.sync_market_notifications",
    "scripts.sync_account_expiry_notifications",
    "scripts.cleanup_notifications",
    "check_system_health.py"
    "scripts.sync_company_master_data",
)

$processes = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match "^python(\.exe)?$" -or $_.Name -match "^powershell(\.exe)?$"
}

$killed = @()

foreach ($proc in $processes) {
    $cmd = $proc.CommandLine
    if ([string]::IsNullOrWhiteSpace($cmd)) {
        continue
    }

    foreach ($target in $targets) {
        if ($cmd -like "*$target*") {
            try {
                Stop-Process -Id $proc.ProcessId -Force
                $killed += [PSCustomObject]@{
                    PID = $proc.ProcessId
                    Name = $proc.Name
                    Match = $target
                }
                Write-Host "Stopped PID=$($proc.ProcessId) [$($proc.Name)] -> $target" -ForegroundColor Yellow
            } catch {}
            break
        }
    }
}

if ($killed.Count -eq 0) {
    Write-Host "No matching weekend-maintenance processes found." -ForegroundColor DarkYellow
} else {
    Write-Host ""
    Write-Host "Stopped $($killed.Count) process(es)." -ForegroundColor Green
    $killed | Format-Table -AutoSize
}