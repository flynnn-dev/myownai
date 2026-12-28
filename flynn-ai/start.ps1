<#
.SYNOPSIS
    Launch FLYNN AI on Windows.
.DESCRIPTION
    Starts the FastAPI backend (which also serves the compiled React dashboard)
    and optionally opens http://127.0.0.1:8000 in your default browser.
#>
param(
    [switch]$Dev,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Host "Creating Python virtual environment in .venv..." -ForegroundColor Cyan
    python -m venv .venv
    & $Python -m pip install --upgrade pip
    & $Python -m pip install -r backend\requirements.txt
}

if (-not (Test-Path (Join-Path $Root ".env"))) {
    Write-Host "No .env file found. Copying .env.example -> .env (edit it to add OPENAI_API_KEY)." -ForegroundColor Yellow
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env")
}

$DistIndex = Join-Path $Root "frontend\dist\index.html"
if (-not $Dev -and -not (Test-Path $DistIndex)) {
    Write-Host "Building React frontend..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "frontend")
    try {
        if (-not (Test-Path "node_modules")) { npm install }
        npm run build
    } finally {
        Pop-Location
    }
}

if ($Dev) {
    Write-Host "Starting FLYNN in dev mode (Backend :8000 + Vite :5173)..." -ForegroundColor Cyan
    $backend = Start-Process -FilePath $Python -ArgumentList "backend\main.py" -WorkingDirectory $Root -PassThru
    try {
        if (-not $NoBrowser) {
            Start-Sleep -Seconds 2
            Start-Process "http://127.0.0.1:5173"
        }
        Push-Location (Join-Path $Root "frontend")
        npm run dev
    } finally {
        if ($backend -and -not $backend.HasExited) {
            Stop-Process -Id $backend.Id -Force
        }
    }
} else {
    Write-Host "Starting FLYNN AI at http://127.0.0.1:8000 ..." -ForegroundColor Cyan
    if (-not $NoBrowser) {
        Start-Job -ScriptBlock {
            Start-Sleep -Seconds 2
            Start-Process "http://127.0.0.1:8000"
        } | Out-Null
    }
    & $Python backend\main.py
}
