# One-click start for AI Music Studio on Windows (used by "Start AI Music Studio.bat").
# Needs Docker Desktop. First start builds the app (10-20 minutes); later starts take seconds.
$ErrorActionPreference = 'Continue'  # 'Stop' would abort on Docker's normal stderr output
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Set-Location $root
$appUrl = 'http://localhost:3000'

function Pause-Exit($msg) { Write-Host "`n$msg" -ForegroundColor Yellow; Read-Host 'Press Enter to close'; exit 1 }

Write-Host '== AI Music Studio ==' -ForegroundColor Cyan

# 1. Docker Desktop installed?
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Start-Process 'https://www.docker.com/products/docker-desktop/'
    Pause-Exit 'Docker Desktop is not installed. Install it from the page that just opened, restart your PC, then run this again.'
}

# 2. Docker running? Start it and wait up to 3 minutes.
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Starting Docker Desktop...'
    $dd = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
    if (Test-Path $dd) { Start-Process $dd }
    $deadline = (Get-Date).AddMinutes(3)
    do { Start-Sleep 5; docker info *> $null } while ($LASTEXITCODE -ne 0 -and (Get-Date) -lt $deadline)
    if ($LASTEXITCODE -ne 0) { Pause-Exit 'Docker Desktop did not start. Open it from the Start menu, wait until it says "running", then try again.' }
}

# 3. First run: create .env with random secrets.
if (-not (Test-Path '.env')) {
    function New-Secret { $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); -join ($b | ForEach-Object { '{0:x2}' -f $_ }) }
    @"
POSTGRES_USER=ams
POSTGRES_PASSWORD=$(New-Secret)
POSTGRES_DB=ams
ENVIRONMENT=development
JWT_SECRET=$(New-Secret)
COOKIE_SECURE=false
PUBLIC_APP_URL=$appUrl
S3_ACCESS_KEY_ID=ams
S3_SECRET_ACCESS_KEY=$(New-Secret)
LYRICS_PROVIDER=local
"@ | Set-Content -Encoding ascii '.env'
    Write-Host 'Created settings file (.env) with new passwords.'
}

# 4. Build (first time) and start.
Write-Host 'Starting the app. The first time this builds everything and can take 10-20 minutes...'
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Pause-Exit 'The app failed to start. Scroll up for the error.' }

# 5. Wait for the web page, then open it.
Write-Host 'Waiting for the app to be ready...'
$deadline = (Get-Date).AddMinutes(5)
$ready = $false
while (-not $ready -and (Get-Date) -lt $deadline) {
    try { Invoke-WebRequest $appUrl -UseBasicParsing -TimeoutSec 5 *> $null; $ready = $true } catch { Start-Sleep 3 }
}
Start-Process $appUrl
Write-Host "`nAI Music Studio is running at $appUrl" -ForegroundColor Green
Write-Host 'It keeps running in the background. Use "Stop AI Music Studio" to turn it off.'
Start-Sleep 5
