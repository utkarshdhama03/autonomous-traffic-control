# Starts the dashboard and opens it in the browser. The first start installs the Python packages and
# builds the web page (needs uv and Node.js). Stop it with Ctrl+C.
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 [-Port 8000] [-NoBrowser]
param([int]$Port = 8000, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'uv is missing: https://docs.astral.sh/uv/' }
if (-not (Test-Path .venv)) {
    uv sync --frozen
    if ($LASTEXITCODE) { throw 'installing the Python packages failed' }
}
if (-not (Test-Path web\dist\index.html)) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'Node.js is missing: https://nodejs.org/' }
    Push-Location web
    try {
        npm ci; if ($LASTEXITCODE) { throw 'npm ci failed' }
        npm run build; if ($LASTEXITCODE) { throw 'building the web page failed' }
    } finally { Pop-Location }
}
$url = "http://127.0.0.1:$Port"
Write-Host "Dashboard: $url  (stop with Ctrl+C)"
if (-not $NoBrowser) {
    Start-Job -ArgumentList $url {
        param($u)
        for ($i = 0; $i -lt 60; $i++) {
            try { Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process $u; return } catch { Start-Sleep 1 }
        }
    } | Out-Null
}
uv run --no-sync atcs serve --port $Port
