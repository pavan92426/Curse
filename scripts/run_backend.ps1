Set-Location "$PSScriptRoot\..\backend"
$env:PYTHONPATH = (Get-Location).Path
if (-not (Test-Path "..\data")) { New-Item -ItemType Directory -Path "..\data" | Out-Null }
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
