[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backend = Join-Path $repoRoot 'backend'
$envPath = Join-Path $repoRoot '.env'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$runtime = Join-Path $repoRoot '.runtime'
$pidFile = Join-Path $runtime 'api.pid'

if (-not (Test-Path $envPath)) { throw 'Missing .env. Run .\scripts\setup.ps1 first.' }
if (-not (Test-Path $python)) { throw 'Missing backend virtual environment. Run .\scripts\setup.ps1 first.' }
Push-Location $repoRoot
try {
    & docker compose up -d db
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose could not start the database.' }
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        & docker compose exec -T db pg_isready | Out-Null
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 2
    }
    if (-not $ready) { throw 'Database did not become ready within 60 seconds.' }
} finally { Pop-Location }

if (Test-Path $pidFile) {
    $oldPid = 0
    [void][int]::TryParse((Get-Content -LiteralPath $pidFile -Raw).Trim(), [ref]$oldPid)
    $oldProcess = if ($oldPid -gt 0) { Get-Process -Id $oldPid -ErrorAction SilentlyContinue } else { $null }
    if ($oldProcess) {
        $actualPath = (Get-CimInstance Win32_Process -Filter "ProcessId = $oldPid").ExecutablePath
        if ($actualPath -and ([IO.Path]::GetFullPath($actualPath) -eq [IO.Path]::GetFullPath($python))) {
            Write-Host "API process already running (PID $oldPid)."
            exit 0
        }
        throw "PID file points to an unrelated process ($oldPid); refusing to stop or replace it."
    }
    Remove-Item -LiteralPath $pidFile -Force
}

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$process = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000') -WorkingDirectory $backend -PassThru -WindowStyle Hidden
Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ascii
Write-Host "API started (PID $($process.Id)): http://127.0.0.1:8000/docs"
Write-Host 'No migrations or GEE authentication were run.'
