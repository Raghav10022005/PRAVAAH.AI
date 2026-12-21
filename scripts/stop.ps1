[CmdletBinding()]
param([switch]$StopDatabase)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repoRoot 'backend\.venv\Scripts\python.exe'
$pidFile = Join-Path $repoRoot '.runtime\api.pid'

if (Test-Path $pidFile) {
    $apiPid = 0
    [void][int]::TryParse((Get-Content -LiteralPath $pidFile -Raw).Trim(), [ref]$apiPid)
    $apiProcess = if ($apiPid -gt 0) { Get-Process -Id $apiPid -ErrorAction SilentlyContinue } else { $null }
    if ($apiProcess) {
        $actualPath = (Get-CimInstance Win32_Process -Filter "ProcessId = $apiPid").ExecutablePath
        if (-not $actualPath -or ([IO.Path]::GetFullPath($actualPath) -ne [IO.Path]::GetFullPath($python))) {
            throw "PID $apiPid is not the project's virtualenv Python; refusing to stop it."
        }
        Stop-Process -Id $apiPid
        Write-Host 'Stopped the tracked API process.'
    }
    Remove-Item -LiteralPath $pidFile -Force
}

if ($StopDatabase) {
    Push-Location $repoRoot
    try {
        & docker compose stop db
        if ($LASTEXITCODE -ne 0) { throw 'Could not stop the Compose database service.' }
    } finally { Pop-Location }
}
Write-Host 'No Docker volumes were deleted. Use -StopDatabase to stop PostGIS too.'
