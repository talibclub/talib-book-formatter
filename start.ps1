$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Push-Location $root
try {
    python -c "import fastapi, uvicorn, docx, lxml, pythainlp, multipart" 2>$null
    if ($LASTEXITCODE -ne 0) { python -m pip install -r backend/requirements.txt }
    if (-not (Test-Path (Join-Path $root 'frontend/node_modules'))) {
        npm --prefix frontend install
    }

    $apiReady = $false
    try { $null = Invoke-RestMethod 'http://127.0.0.1:8002/templates' -TimeoutSec 2; $apiReady = $true } catch {}
    if (-not $apiReady) {
        Start-Process -FilePath python -ArgumentList @('-m','uvicorn','main:app','--app-dir','backend','--host','127.0.0.1','--port','8002','--reload') -WorkingDirectory $root -WindowStyle Hidden
    }
    $webReady = $false
    try { $null = Invoke-WebRequest 'http://127.0.0.1:5173' -TimeoutSec 2 -UseBasicParsing; $webReady = $true } catch {}
    if (-not $webReady) {
        Start-Process -FilePath npm.cmd -ArgumentList @('run','dev','--','--host','127.0.0.1') -WorkingDirectory (Join-Path $root 'frontend') -WindowStyle Hidden
    }
    Start-Sleep -Seconds 3
    Start-Process 'http://127.0.0.1:5173'
    Write-Host 'Talib Club เปิดที่ http://127.0.0.1:5173'
} finally {
    Pop-Location
}
