$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Missing virtual environment. Run python -m venv .venv in the project folder, then install requirements.txt.'
}

$oldLocal = $env:PILOT_LOCAL
$oldState = $env:PILOT_STATE
Push-Location -LiteralPath $PSScriptRoot
try {
    & $python -c 'import uvicorn, fastapi, multipart, pymupdf, pptx'
    if ($LASTEXITCODE -ne 0) {
        throw 'Missing dependencies. Run .\.venv\Scripts\python.exe -m pip install -r requirements.txt in the project folder.'
    }
    $env:PILOT_LOCAL = '1'
    $env:PILOT_STATE = Join-Path $env:LOCALAPPDATA 'PDFPilot/jobs8774'
    & $python -m uvicorn pilot_app:app --host 127.0.0.1 --port 8774 --no-access-log
    if ($LASTEXITCODE -ne 0) {
        throw "Server stopped with exit code $LASTEXITCODE."
    }
}
finally {
    $env:PILOT_LOCAL = $oldLocal
    $env:PILOT_STATE = $oldState
    Pop-Location
}
