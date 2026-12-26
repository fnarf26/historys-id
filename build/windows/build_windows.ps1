$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$DistDir = Join-Path $ProjectRoot "dist"
$WorkDir = Join-Path $ProjectRoot "build\windows\output"
$SpecFile = Join-Path $ProjectRoot "build\windows\historys_id.spec"

if (-not (Test-Path $VenvPython)) {
    Write-Host "==> Membuat virtual environment Windows (.venv)..." -ForegroundColor Cyan
    python -m venv (Join-Path $ProjectRoot ".venv")
}

Write-Host "==> Memastikan dependensi & PyInstaller terpasang..." -ForegroundColor Cyan
& $VenvPython -m pip install -r (Join-Path $ProjectRoot "requirements.txt")
& $VenvPython -m pip install "pyinstaller>=6.10.0"

Write-Host "==> 1. Membuat ikon Windows (.ico)..." -ForegroundColor Cyan
& $VenvPython (Join-Path $ProjectRoot "build\windows\make_ico.py")

Write-Host "==> 2. Membangun HISTORYS.ID.exe dengan PyInstaller..." -ForegroundColor Cyan
if (Test-Path $WorkDir) {
    Remove-Item -Recurse -Force $WorkDir
}
$ExeOut = Join-Path $DistDir "HISTORYS.ID.exe"
if (Test-Path $ExeOut) {
    Remove-Item -Force $ExeOut
}

& $VenvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --distpath $DistDir `
    --workpath $WorkDir `
    $SpecFile

Write-Host ""
Write-Host "==> Build Windows selesai!" -ForegroundColor Green
Write-Host "    EXE : $ExeOut" -ForegroundColor Green
