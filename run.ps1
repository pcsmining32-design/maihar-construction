# Earthwork Project Management - start the local app
# Run:  .\run.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
}

# Make sure folders exist even on a fresh copy that skipped setup.
foreach ($d in @("data", "exports", "backups", "logs")) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null }
}

# Fail early with a clear message instead of a stack trace in the browser.
& $py -c "import flask, openpyxl, reportlab" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Dependencies missing. Pehle setup chalayein:" -ForegroundColor Red
    Write-Host "    powershell -ExecutionPolicy Bypass -File .\setup.ps1" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "Earthwork PM starting on http://127.0.0.1:5000" -ForegroundColor Green
Write-Host "Band karne ke liye Ctrl+C dabayein." -ForegroundColor DarkGray
Write-Host ""

Start-Process "http://127.0.0.1:5000"
& $py app.py
