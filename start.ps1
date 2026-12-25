# BlendVoice one-command start (GUI bar + push-to-talk)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PYTHONPATH = (Join-Path $root "src") + ";" + $env:PYTHONPATH

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "python was not found on PATH." -ForegroundColor Red
    exit 1
}

$missing = @()
foreach ($m in @("mss", "PIL", "httpx", "psutil", "numpy", "sounddevice", "faster_whisper", "onnxruntime", "tokenizers")) {
    python -c ("import {0}" -f $m) 2>$null
    if ($LASTEXITCODE -ne 0) { $missing += $m }
}
if ($missing.Count -gt 0) {
    Write-Host ("Missing dependencies: {0}" -f ($missing -join ", ")) -ForegroundColor Yellow
    Write-Host "Installing from requirements.txt..."
    python -m pip install -r (Join-Path $root "requirements.txt")
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

python -m blendvoice @args
exit $LASTEXITCODE