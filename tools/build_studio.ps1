<#
.SYNOPSIS
    Genera tools\TrellisStudio.exe (Carnivores Model Studio) con PyInstaller.

.DESCRIPTION
    Crea el entorno tools\.venv si no existe, instala requirements-studio.txt y
    empaqueta tools\studio.py en un unico .exe con ventana (sin consola).
    El .exe busca la carpeta del juego (la que contiene HUNTDAT) subiendo desde
    su propia ubicacion, asi que debe quedarse dentro del proyecto.
#>
$ErrorActionPreference = 'Stop'
$tools = $PSScriptRoot
$venv = Join-Path $tools '.venv'
$python = Join-Path $venv 'Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host 'Creando el entorno de Python en tools\.venv...'
    $py = Get-Command python, py -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $py) { Write-Error 'Hace falta Python 3.10 o superior (https://www.python.org/downloads/).' }
    & $py.Source -m venv $venv
}
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -r (Join-Path $tools 'requirements-studio.txt')
if ($LASTEXITCODE -ne 0) { Write-Error 'No se pudieron instalar las dependencias.' }

$work = Join-Path $tools 'build'
# Los avisos de PyInstaller van a stderr; con 'Stop' PowerShell 5 los trataria como errores
$ErrorActionPreference = 'Continue'
& $python -m PyInstaller --noconfirm --onefile --windowed --name TrellisStudio `
    --distpath $tools --workpath $work --specpath $work `
    --paths $tools --collect-data gradio_client `
    --hidden-import carfile --collect-all xatlas `
    (Join-Path $tools 'studio.py') 2>&1 | Where-Object { "$_" -match 'ERROR|completed successfully' } | ForEach-Object { "$_" }
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) { Write-Error "PyInstaller fallo (codigo $code)." }

Write-Host "Listo: $(Join-Path $tools 'TrellisStudio.exe')" -ForegroundColor Green
