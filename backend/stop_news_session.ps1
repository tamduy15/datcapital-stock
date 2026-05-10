$ErrorActionPreference = "SilentlyContinue"

Write-Host "Stopping DatCapital news session..." -ForegroundColor Cyan

$targets = @(
    "scripts.sync_recent_articles",
    "scripts.sync_cafef_articles",
    "scripts.enrich_news_images",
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
    Write-Host "No matching news-session processes found." -ForegroundColor DarkYellow
} else {
    Write-Host ""
    Write-Host "Stopped $($killed.Count) process(es)." -ForegroundColor Green
    $killed | Format-Table -AutoSize
}