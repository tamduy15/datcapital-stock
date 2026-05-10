$ErrorActionPreference = "SilentlyContinue"

Write-Host "Stopping DatCapital day session..." -ForegroundColor Cyan

$targets = @(
    "uvicorn app.main:app",
    "scripts.run_app_realtime_stream",
    "scripts.sync_hot_signals",
    "scripts.sync_market_index_snapshot",
    "scripts.sync_market_ranking_snapshot",
    "check_system_health.py"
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
    Write-Host "No matching day-session processes found." -ForegroundColor DarkYellow
} else {
    Write-Host ""
    Write-Host "Stopped $($killed.Count) process(es)." -ForegroundColor Green
    $killed | Format-Table -AutoSize
}