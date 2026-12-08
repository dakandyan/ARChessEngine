$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $PSScriptRoot '.runtime'
        $env:UV_PYTHON_BIN_DIR = Join-Path $PSScriptRoot '.runtime-bin'
        $env:UV_CACHE_DIR = Join-Path $PSScriptRoot '.uv-cache'
        uv venv --python 3.11 .venv
    } else {
        py -3.11 -m venv .venv
    }
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.11 or uv, then run Setup.ps1 again.' }
}
$requirements = if (Test-Path -LiteralPath 'requirements-lock.txt') { 'requirements-lock.txt' } else { 'requirements.txt' }
if (Get-Command uv -ErrorAction SilentlyContinue) {
    $env:UV_CACHE_DIR = Join-Path $PSScriptRoot '.uv-cache'
    uv pip install --python '.venv\Scripts\python.exe' -r $requirements
} else {
    & '.venv\Scripts\python.exe' -m pip install -r $requirements
}
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& '.venv\Scripts\python.exe' setup_assets.py
if ($LASTEXITCODE -ne 0) { throw 'Asset download failed. Check your connection and retry.' }
Write-Host 'Ready. Open main.py in VS Code and click Run Python File.'
