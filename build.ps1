<#
.SYNOPSIS
    Compila el renderer de Carnivores 2 (v_d3d / v_soft) con Visual Studio 2019/2022.

.DESCRIPTION
    El proyecto original (C2.dsp) es de Visual C++ 6 y MSBuild no lo abre, asi que
    este script llama directamente a cl, rc y link con los mismos defines que el .dsp.
    Busca Visual Studio con vswhere y carga su entorno x86 (vcvars32.bat).

    Resultado: v_d3d.ren (o v_soft.ren) en la raiz del proyecto, junto a los DLL de
    audio. No se genera ningun .exe: el juego se abre desde el lanzador (IceAge.exe),
    que ejecuta el .ren de la opcion de video elegida. Con -DebugBuild:
    v_d3d_debug.ren (el lanzador no lo usa; sirve para -Run o un depurador).
    Los .obj y el .pdb quedan en Build\<Renderer>_<Release|Debug>\.
    Se enlaza con el runtime estatico (/MT), asi que no necesita el redistribuible
    de Visual C++.

.PARAMETER Renderer
    D3D (por defecto) o Soft. 3DFX no esta soportado: necesita el SDK de Glide.

.PARAMETER DebugBuild
    Compila sin optimizar y con simbolos de depuracion (.pdb).

.PARAMETER Rebuild
    Recompila todos los archivos, no solo los modificados.

.PARAMETER GameDir
    Carpeta de una instalacion de Carnivores 2 (la que contiene HUNTDAT).
    Copia alli el .ren compilado (el original queda como .ren.orig) y genera
    HUNTDAT\UTAH.CAR si falta.

.PARAMETER Run
    Abre una partida al terminar, sin pasar por el menu: en -GameDir si se indico,
    si no en la raiz del proyecto (necesita HUNTDAT\ al lado).

.PARAMETER Map
    Con -Run: zona de caza, por ejemplo AREA1 (HUNTDAT\AREAS\AREA1).

.PARAMETER Dinos
    Con -Run: especies de caza, como el parametro din= del lanzador
    (mascara de bits: 1 = Parasaurolophus, 2 = Ankylosaurus, 4 = Stegosaurus, ...).

.PARAMETER Weapons
    Con -Run: armas, como el parametro wep= del lanzador (mascara de bits).

.EXAMPLE
    .\build.ps1
.EXAMPLE
    .\build.ps1 -Renderer Soft -Rebuild
.EXAMPLE
    .\build.ps1 -GameDir "C:\Juegos\Carnivores 2" -Run -Map AREA1 -Dinos 1 -Weapons 1
#>
[CmdletBinding()]
param(
    [ValidateSet('D3D', 'Soft')]
    [string]$Renderer = 'D3D',
    [switch]$DebugBuild,
    [switch]$Rebuild,
    [string]$GameDir,
    [switch]$Run,
    [string]$Map = 'AREA1',
    [int]$Dinos = 1,
    [int]$Weapons = 1
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

# -- Localizar Visual Studio y cargar su entorno x86
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path $vswhere)) {
    Write-Error @'
No se encontro Visual Studio. Instala las Build Tools de Visual Studio 2022 con:
  winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.Windows11SDK.22621 --includeRecommended"
'@
}
$vsPath = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vsPath) { Write-Error 'Visual Studio esta instalado pero sin las herramientas de C++ (VC.Tools.x86.x64).' }
$vcvars = Join-Path $vsPath 'VC\Auxiliary\Build\vcvars32.bat'

# cmd.exe con ruta completa: otros cmd en el PATH (msys, devkitPro) no sirven
$cmd = Join-Path $env:SystemRoot 'System32\cmd.exe'
& $cmd /c "`"$vcvars`" >nul 2>nul && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { Set-Item "env:$($Matches[1])" $Matches[2] }
}
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) { Write-Error "No se pudo cargar el entorno de $vcvars" }

# -- Configuracion (mismos defines y librerias que C2.dsp)
$name = if ($Renderer -eq 'D3D') { 'v_d3d' } else { 'v_soft' }
$define = if ($Renderer -eq 'D3D') { '_d3d' } else { '_soft' }
$config = if ($DebugBuild) { "${Renderer}_Debug" } else { "${Renderer}_Release" }
$outDir = Join-Path $root "Build\$config"
New-Item -ItemType Directory -Force $outDir | Out-Null
# Las herramientas reciben rutas relativas a $root (sin espacios): una ruta absoluta con
# espacios y barra final ("...\") rompe las comillas de la linea de comandos de cl
$rel = "Build\$config"
# Debug con otro nombre, para no pisar el renderer Release que usa el lanzador
$outName = if ($DebugBuild) { "${name}_debug" } else { $name }

$sources = 'Audio_DLL.cpp', 'Characters.cpp', 'Combat.cpp', 'Game.cpp', 'Hunt2.cpp', 'IceAge.cpp', 'Interface.cpp',
           'mathematics.cpp', 'Render3DFX.cpp', 'renderd3d.cpp', 'RenderSoft.cpp', 'Projectiles.cpp', 'Resources.cpp', 'Suit.cpp'
# Cualquier cambio en estos obliga a recompilar todo (renderasm.cpp se incluye desde RenderSoft.cpp;
# build.ps1 porque contiene las opciones del compilador)
$headers = 'Hunt.h', 'Audio.h', 'resource.h', 'renderasm.cpp', 'build.ps1' | ForEach-Object { Join-Path $root $_ }

$clFlags = @('/nologo', '/c', '/W3', '/wd4244', '/wd4305', '/wd4996', '/wd4018', '/wd4101',
             '/D', 'WIN32', '/D', '_WINDOWS', '/D', $define,
             '/D', 'NO_STRICT', # como en VC6: handles de GDI sin tipos estrictos (SelectObject -> HBITMAP)
             '/Zc:forScope-',   # el codigo es de VC6: reutiliza variables declaradas en un for
             '/permissive', '/EHsc', "/Fo$rel\", "/Fd$rel\")
if ($DebugBuild) { $clFlags += '/Od', '/Zi', '/MTd', '/D', '_DEBUG' }
else { $clFlags += '/O2', '/MT', '/D', 'NDEBUG' }

$libs = 'kernel32.lib', 'user32.lib', 'gdi32.lib', 'advapi32.lib', 'shell32.lib', 'ole32.lib',
        'winmm.lib', 'ddraw.lib', 'dsound.lib', 'dxguid.lib', 'wsock32.lib', 'legacy_stdio_definitions.lib'

# -- Compilar (solo lo que cambio, salvo -Rebuild)
$newestHeader = ($headers | Where-Object { Test-Path $_ } | ForEach-Object { (Get-Item $_).LastWriteTime } | Measure-Object -Maximum).Maximum
$toCompile = @(foreach ($src in $sources) {
    $obj = Join-Path $outDir ([IO.Path]::ChangeExtension($src, '.obj'))
    if ($Rebuild -or -not (Test-Path $obj)) { $src; continue }
    $objTime = (Get-Item $obj).LastWriteTime
    if ((Get-Item (Join-Path $root $src)).LastWriteTime -gt $objTime -or $newestHeader -gt $objTime) { $src }
})

Push-Location $root
# Los avisos de cl/link van a stderr; con 'Stop' PowerShell 5 los trataria como errores fatales
$ErrorActionPreference = 'Continue'
try {
    if ($toCompile.Count) {
        Write-Host "Compilando $config ($($toCompile.Count) archivos) con $vsPath"
        # D9035 solo avisa de que /Zc:forScope- esta obsoleto
        & cl.exe @clFlags @toCompile 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch 'D9035' -and $_ -notmatch '^\S+\.cpp$' }
        if ($LASTEXITCODE -ne 0) { Write-Host 'La compilacion fallo.' -ForegroundColor Red; exit 1 }
    }
    else { Write-Host "$config esta al dia, no hay nada que compilar." }

    # resource.rc incluye afxres.h (MFC); con winres.h del Windows SDK basta
    New-Item -ItemType Directory -Force "$rel\include" | Out-Null
    Set-Content "$rel\include\afxres.h" "#include <winres.h>`r`n#ifndef IDC_STATIC`r`n#define IDC_STATIC (-1)`r`n#endif" -Encoding ascii
    & rc.exe /nologo /i "$rel\include" /fo "$rel\resource.res" resource.rc
    if ($LASTEXITCODE -ne 0) { Write-Host 'Fallo el compilador de recursos.' -ForegroundColor Red; exit 1 }

    # -- Enlazar
    $objs = $sources | ForEach-Object { "$rel\" + [IO.Path]::ChangeExtension($_, '.obj') }
    # El renderer va a la raiz del proyecto, junto al lanzador y a los DLL de audio (A_DS3D.DLL...)
    $linkFlags = @('/nologo', '/subsystem:windows', '/machine:X86', "/out:$outName.ren")
    # Sin enlace incremental, para que no quede un .ilk en la raiz
    if ($DebugBuild) { $linkFlags += '/debug', '/incremental:no', "/pdb:$rel\$name.pdb" }
    & link.exe @linkFlags @objs "$rel\resource.res" @libs
    if ($LASTEXITCODE -ne 0) { Write-Host 'El enlace fallo.' -ForegroundColor Red; exit 1 }
}
finally { Pop-Location; $ErrorActionPreference = 'Stop' }

$ren = Join-Path $root "$outName.ren"
Write-Host "Listo: $ren" -ForegroundColor Green

# -- Instalar en una copia del juego
if ($GameDir) {
    $huntdat = Join-Path $GameDir 'HUNTDAT'
    if (-not (Test-Path $huntdat)) { Write-Error "No existe ${huntdat}: -GameDir debe ser la carpeta de Carnivores 2." }

    # Siempre con el nombre que usa el lanzador, tambien para una compilacion Debug
    $dst = Join-Path $GameDir "$name.ren"
    if ((Test-Path $dst) -and -not (Test-Path "$dst.orig")) { Copy-Item $dst "$dst.orig" }  # copia del original, una sola vez
    Copy-Item $ren $dst -Force
    Write-Host "Copiado a $dst (el original queda como $name.ren.orig)"

    if (-not (Test-Path (Join-Path $huntdat 'UTAH.CAR'))) {
        $python = Get-Command python, py -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($python) {
            & $python.Source (Join-Path $root 'tools\gen_utahraptor.py') $huntdat
            if ($LASTEXITCODE -ne 0) { Write-Warning 'Fallo tools\gen_utahraptor.py; el juego funciona igual, sin Utahraptors.' }
        }
        else { Write-Warning 'No hay Python para generar HUNTDAT\UTAH.CAR (tools\gen_utahraptor.py).' }
    }

    $res = Join-Path $huntdat '_RES.TXT'
    if ((Test-Path $res) -and -not (Select-String -Path $res -Pattern "UTAH\.CAR" -Quiet)) {
        Write-Warning "$res no define el Utahraptor: el juego funciona, pero sin Utahraptors. El bloque a anadir esta en PLAN_DE_TRABAJO.md, seccion 13.4."
    }
}

# -- Ejecutar
if ($Run) {
    $gameDirRun = if ($GameDir) { $GameDir } else { $root }
    if (-not (Test-Path (Join-Path $gameDirRun 'HUNTDAT'))) { Write-Error "No hay HUNTDAT\ en ${gameDirRun}: el juego no tiene datos que cargar." }
    $gameRen = if ($GameDir) { Join-Path $GameDir "$name.ren" } else { $ren }
    # Mismos parametros que pasa el lanzador (din= se multiplica por 1024 en ProcessCommandLine)
    $gameArgs = "prj=HUNTDAT\AREAS\$Map din=$Dinos wep=$Weapons"
    Write-Host "Ejecutando $gameRen $gameArgs"
    # Start-Process no abre archivos .ren; sin el shell, CreateProcess acepta cualquier extension
    $psi = New-Object System.Diagnostics.ProcessStartInfo $gameRen, $gameArgs
    $psi.UseShellExecute = $false
    $psi.WorkingDirectory = $gameDirRun
    [System.Diagnostics.Process]::Start($psi) | Out-Null
}
