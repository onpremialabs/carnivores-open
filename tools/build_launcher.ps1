<#
.SYNOPSIS
    Genera CarnivoresMenu.exe (menu de caza con todas las criaturas) con PyInstaller.
.DESCRIPTION
    Usa el entorno tools\.venv (el mismo que el Model Studio; lo crea si falta) y deja el .exe en la raiz del juego,
    junto a HUNTDAT\, que es donde lo busca.
#>
$ErrorActionPreference = 'Stop'
$tools = $PSScriptRoot
$root = Split-Path $tools -Parent
$python = Join-Path $tools '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $venv = Join-Path $tools '.venv'
    if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv $venv }
    else { & python -m venv $venv }
    if (-not (Test-Path $python)) { Write-Error 'No se pudo crear tools\.venv: hace falta Python 3.10 o superior.' }
}
& $python -m pip install --quiet pillow pyinstaller
$work = Join-Path $tools 'build'
$ErrorActionPreference = 'Continue'
& $python -m PyInstaller --noconfirm --onefile --windowed --name CarnivoresMenu `
    --distpath $root --workpath $work --specpath $work `
    --icon (Join-Path $root 'action.ico') `
    (Join-Path $tools 'launcher.py') 2>&1 | Where-Object { "$_" -match 'ERROR|completed successfully' } | ForEach-Object { "$_" }
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) { Write-Error "PyInstaller fallo (codigo $code)." }
Write-Host "Listo: $(Join-Path $root 'CarnivoresMenu.exe')" -ForegroundColor Green
