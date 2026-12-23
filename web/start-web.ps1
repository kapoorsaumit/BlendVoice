# Starts the web input bar (Dictation Dune in ./web) together with the BlendVoice
# bridge, then opens the browser.
#
#   .\web\start-web.ps1
#
# 1. `python -m blendvoice --bridge` runs headless and listens on 127.0.0.1:8765
#    (POST /task {"text": ...}) - the web input bar sends finished transcripts there.
# 2. Vite serves ./web on http://localhost:5173 and opens it.
# Environment variables (BLENDVOICE_API_KEY, BLENDVOICE_ADAPTER, ...) are inherited.
$ErrorActionPreference = "Stop"
$web = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $web
if (-not $env:PYTHONPATH) { $env:PYTHONPATH = Join-Path $root "src" }

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "python was not found on PATH." -ForegroundColor Red
    exit 1
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "npm (Node.js) was not found on PATH; the web input bar needs Node." -ForegroundColor Red
    exit 1
}

$bridge = Start-Process -FilePath "python" -ArgumentList "-m", "blendvoice", "--bridge" -WorkingDirectory $root -PassThru -WindowStyle Minimized
Write-Host ("BlendVoice bridge started (pid {0}) on http://127.0.0.1:8765 - its log is in ~/.blendvoice/blendvoice.log" -f $bridge.Id) -ForegroundColor Cyan
try {
    Push-Location $web
    if (-not (Test-Path (Join-Path $web "node_modules"))) {
        Write-Host "Installing web dependencies (npm install)..."
        npm install --no-audit --no-fund
    }
    npm run dev -- --open
} finally {
    Pop-Location
    if ($bridge -and -not $bridge.HasExited) { Stop-Process -Id $bridge.Id -Force -ErrorAction SilentlyContinue }
}
