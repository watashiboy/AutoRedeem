$ErrorActionPreference = "Continue"
$Host.UI.RawUI.WindowTitle = "Auto Redeem Monitor"
$projectRoot = if ($PSScriptRoot) { $PSScriptRoot } else { "D:\Project\Auto Redeem" }
Set-Location -LiteralPath $projectRoot
Write-Host "Starting Auto Redeem monitor..." -ForegroundColor Cyan
Write-Host "Close this window or press Ctrl+C to stop." -ForegroundColor DarkGray
Write-Host ""

function Get-MonitorPythonProcesses {
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and
            ($_.CommandLine -match 'main\.py') -and
            (($_.ExecutablePath -like "$projectRoot\.venv\Scripts\*") -or
             ($_.CommandLine -like "*$projectRoot*main.py*"))
        }
}

# Latest instance wins: stop any monitor already running from this project,
# then start fresh. Only processes launched from this project are matched.
$existing = @(Get-MonitorPythonProcesses)
if ($existing.Count -gt 0) {
    $existingIds = ($existing | ForEach-Object { $_.ProcessId }) -join ', '
    Write-Host "Existing monitor detected (PID $existingIds); stopping it so this latest instance takes over..." -ForegroundColor Yellow
    $knownIds = @($existing | ForEach-Object { $_.ProcessId })
    $roots = @($existing | Where-Object { $knownIds -notcontains $_.ParentProcessId })
    if ($roots.Count -eq 0) { $roots = $existing }
    foreach ($proc in $roots) {
        & taskkill.exe /PID $proc.ProcessId /T /F 2>$null | Out-Null
    }
    $deadline = (Get-Date).AddSeconds(10)
    $remaining = @()
    do {
        Start-Sleep -Milliseconds 500
        $remaining = @(Get-MonitorPythonProcesses)
        foreach ($proc in $remaining) {
            Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
        }
    } while ($remaining.Count -gt 0 -and (Get-Date) -lt $deadline)
    if ($remaining.Count -gt 0) {
        $remainingIds = ($remaining | ForEach-Object { $_.ProcessId }) -join ', '
        Write-Host "Warning: previous monitor is still running (PID $remainingIds); the new instance may be blocked by the instance lock." -ForegroundColor Red
    } else {
        Write-Host "Previous monitor stopped." -ForegroundColor DarkGray
    }
    Write-Host ""
}

& ".\.venv\Scripts\python.exe" main.py
$exitCode = $LASTEXITCODE
Write-Host ""
if ($exitCode -ne 0) {
    Write-Host "Monitor exited with code $exitCode." -ForegroundColor Yellow
    # If a newer instance has taken over, close immediately instead of waiting.
    $deadline = (Get-Date).AddSeconds(5)
    $replacementRunning = $false
    do {
        if (@(Get-MonitorPythonProcesses).Count -gt 0) {
            $replacementRunning = $true
            break
        }
        Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)
    if (-not $replacementRunning) {
        Write-Host "Press Enter to close."
        [void][System.Console]::ReadLine()
    }
}
# Normal stop (Ctrl+C): fall through so the window closes right away, no Enter needed.
