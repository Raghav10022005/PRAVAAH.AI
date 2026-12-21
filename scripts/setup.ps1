[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backend = Join-Path $repoRoot 'backend'
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'
$envPath = Join-Path $repoRoot '.env'
$envExample = Join-Path $repoRoot '.env.example'

if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Python launcher "py" was not found. Install Python 3.15 or 3.12 and enable the launcher.' }
$installedPythonList = (& py -0p 2>&1 | Out-String)
$selectedPythonVersion = $null
foreach ($candidateVersion in @('3.15', '3.12')) {
    if ($installedPythonList -match "(?m)^\s*-V:$([regex]::Escape($candidateVersion))(?:[-\s*]|$)") {
        $selectedPythonVersion = $candidateVersion
        break
    }
}
if (-not $selectedPythonVersion) { throw 'Python 3.15 or Python 3.12 is required (py -3.15 or py -3.12).' }
Write-Host "Selected Python $selectedPythonVersion."
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI was not found. Install/start Docker Desktop with Compose.' }
& docker compose version
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose is unavailable.' }

if (-not (Test-Path $venvPython)) {
    & py "-$selectedPythonVersion" -m venv (Join-Path $backend '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
} else {
    $existingVenvVersion = (& $venvPython --version 2>&1 | Out-String).Trim()
    if ($existingVenvVersion -notmatch '^Python 3\.(12|15)(\.|$)') {
        throw "Existing backend virtual environment uses an unsupported interpreter ($existingVenvVersion). It was preserved; recreate it manually with Python $selectedPythonVersion if desired."
    }
    Write-Host "Preserving existing $existingVenvVersion virtual environment."
}
& $venvPython -m pip install -r (Join-Path $backend 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

if (-not (Test-Path $envPath)) {
    $template = Get-Content -LiteralPath $envExample -Raw
    $passwordBytes = New-Object byte[] 32
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $random.GetBytes($passwordBytes) } finally { $random.Dispose() }
    $password = [Convert]::ToBase64String($passwordBytes).TrimEnd('=').Replace('+', 'A').Replace('/', 'B')
    $urlPassword = [Uri]::EscapeDataString($password)
    $localEnv = $template.Replace('__GENERATE_LOCAL_PASSWORD__', $urlPassword)
    Set-Content -LiteralPath $envPath -Value $localEnv -Encoding utf8 -NoNewline
    Write-Host 'Created a private .env with a generated local database password.'
} else {
    Write-Host 'Existing .env preserved.'
}

Write-Host 'Setup complete. Review your private .env, then run .\scripts\start.ps1.'
