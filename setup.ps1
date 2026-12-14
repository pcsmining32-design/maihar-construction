# Earthwork Project Management - one-time Windows setup
# Run from PowerShell:  powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host ""
Write-Host "=== Earthwork PM setup ===" -ForegroundColor Cyan

# 1. Python check
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "Python nahi mila. python.org se Python 3.10+ install karein" -ForegroundColor Red
    Write-Host "aur install ke waqt 'Add python.exe to PATH' tick karein." -ForegroundColor Red
    exit 1
}
$version = & python --version 2>&1
Write-Host "Python: $version"

# 2. Virtual environment (keeps the system Python clean)
if (-not (Test-Path ".venv")) {
    Write-Host "Virtual environment bana rahe hain (.venv) ..." -ForegroundColor Yellow
    python -m venv .venv
}
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host ".venv banane me problem hui. System Python se try karte hain." -ForegroundColor Yellow
    $py = "python"
}

# 3. Dependencies
Write-Host "Packages install ho rahe hain (Flask, openpyxl, reportlab) ..." -ForegroundColor Yellow
& $py -m pip install --upgrade pip --quiet
& $py -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    Write-Host "Package install fail hua. Internet ya proxy check karein." -ForegroundColor Red
    exit 1
}

# 4. Folders + database
foreach ($d in @("data", "exports", "backups", "logs")) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null }
}
Write-Host "Database initialize kar rahe hain ..." -ForegroundColor Yellow
& $py -c "import database; database.init_db(); print('Database ready:', __import__('config').DB_PATH)"

# 5. Test run
Write-Host "Automated tests chala rahe hain ..." -ForegroundColor Yellow
& $py -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) {
    Write-Host "Kuch tests fail hue. Upar ka output dekhein." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Ab run karne ke liye:  .\run.ps1" -ForegroundColor Green
Write-Host "Browser me khulega:     http://127.0.0.1:5000" -ForegroundColor Green
