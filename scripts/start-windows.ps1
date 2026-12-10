$ErrorActionPreference = 'Stop'

function Invoke-Checked {
    param([string] $Program, [string[]] $Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE" }
}

Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    Invoke-Checked -Program uv -Arguments @('sync', '--locked', '--python', '3.12')
    Invoke-Checked -Program npm.cmd -Arguments @('--prefix', 'frontend', 'ci', '--no-audit', '--no-fund')
    Invoke-Checked -Program npm.cmd -Arguments @('--prefix', 'frontend', 'run', 'build')
    Invoke-Checked -Program uv -Arguments @('run', '--locked', 'alembic', '-c', 'backend/alembic.ini', 'upgrade', 'head')
    Set-Location backend
    Invoke-Checked -Program uv -Arguments @('run', '--locked', 'python', '-m', 'app.main')
}
finally {
    Pop-Location
}
