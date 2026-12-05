# Stops AI Music Studio (your songs and settings are kept).
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..\..'))
docker compose stop
Write-Host 'AI Music Studio stopped. Your data is kept.' -ForegroundColor Green
Start-Sleep 3
