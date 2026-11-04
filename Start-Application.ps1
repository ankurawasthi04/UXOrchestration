$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCommand) {
    $dockerPath = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe'
    if (-not (Test-Path -LiteralPath $dockerPath)) {
        $dockerPath = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'
    }
    if (-not (Test-Path -LiteralPath $dockerPath)) {
        throw 'Docker Desktop is required. Install it, start its Linux engine, and run this script again.'
    }
} else { $dockerPath = $dockerCommand.Source }
& $dockerPath info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for its Linux engine to be ready.' }
& $dockerPath compose up --build -d
if ($LASTEXITCODE -ne 0) { throw 'Application startup failed. Review the Docker output above.' }
& $dockerPath compose ps
Write-Host 'Portal: http://localhost:8080'
Write-Host 'API documentation: http://localhost:8000/docs'
