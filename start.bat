@echo off
setlocal enableextensions
cd /d "%~dp0"
title Carnivores - construir todo

rem ---------------------------------------------------------------------------
rem  start.bat: construye todo lo necesario para jugar con los cambios de este repositorio.
rem
rem  Hacen falta los datos del juego (HUNTDAT\), Visual Studio 2019/2022 (o las Build Tools)
rem  y Python 3.10 o superior. IceAge.exe es opcional.
rem
rem    start.bat           compila el juego y prepara el menu: parchea IceAge.exe o, si no
rem                        esta, genera CarnivoresMenu.exe (pregunta por el Model Studio)
rem    start.bat studio    ademas genera tools\TrellisStudio.exe sin preguntar
rem    start.bat play      al terminar abre el menu
rem ---------------------------------------------------------------------------

set WANT_STUDIO=
set WANT_PLAY=
for %%A in (%*) do (
  if /i "%%A"=="studio" set WANT_STUDIO=1
  if /i "%%A"=="play" set WANT_PLAY=1
)

echo.
echo === 1/5  Comprobando requisitos ===
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY ( where python >nul 2>nul && set PY=python )
if not defined PY (
  echo [ERROR] No encuentro Python. Instalalo desde https://www.python.org/downloads/ y marca "Add python.exe to PATH".
  goto :fail
)
echo Python: %PY%
if not exist "HUNTDAT\_RES.TXT" (
  echo [AVISO] No hay HUNTDAT\_RES.TXT: copia este repositorio dentro de una instalacion de Carnivores Ice Age.
  echo         Se compilara el juego, pero no se podra parchear el menu.
)

echo.
echo === 2/5  Compilando el juego (Direct3D y software) ===
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1"
if errorlevel 1 ( echo [ERROR] Fallo la compilacion Direct3D. & goto :fail )
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" -Renderer Soft
if errorlevel 1 ( echo [ERROR] Fallo la compilacion por software. & goto :fail )

echo.
echo === 3/5  Instalando las librerias de Python de las herramientas ===
%PY% -m pip install --quiet --disable-pip-version-check pillow numpy capstone pefile keystone-engine
if errorlevel 1 ( echo [ERROR] No se pudieron instalar las librerias de Python. & goto :fail )

echo.
echo === 4/5  Menu del juego ===
set MENU=CarnivoresMenu.exe
if exist "IceAge.exe" (
  set MENU=IceAge.exe
  %PY% tools\patch_iceage.py IceAge.exe
  if errorlevel 1 ( echo [ERROR] Fallo el parche de IceAge.exe. Esta cerrado el juego? & goto :fail )
) else (
  echo No hay IceAge.exe: se genera el menu propio, CarnivoresMenu.exe.
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\build_launcher.ps1"
  if errorlevel 1 ( echo [ERROR] No se pudo generar CarnivoresMenu.exe. Esta cerrado el menu? & goto :fail )
)
if exist "HUNTDAT\UTAH.CAR" (
  %PY% tools\make_menu_extras.py
  if errorlevel 1 echo [AVISO] No se pudieron generar las imagenes de las criaturas nuevas del menu.
) else (
  echo [AVISO] Faltan los modelos de las criaturas de Carnivores 1/2 en HUNTDAT\: se omiten sus imagenes del menu.
)

echo.
echo === 5/5  Carnivores Model Studio ===
if not defined WANT_STUDIO (
  choice /c SN /m "Generar tools\TrellisStudio.exe (tarda unos minutos y descarga paquetes)"
  if not errorlevel 2 set WANT_STUDIO=1
)
if defined WANT_STUDIO (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\build_studio.ps1"
  if errorlevel 1 echo [AVISO] No se pudo generar el Model Studio.
) else (
  echo Omitido.
)

echo.
echo ===========================================================================
echo  Listo.
echo    v_d3d.ren y v_soft.ren   el juego (elige "Software" en Options)
echo    %MENU%   abre este ejecutable para jugar
echo ===========================================================================
if defined WANT_PLAY start "" "%MENU%"
endlocal
pause
exit /b 0

:fail
echo.
echo La construccion se detuvo. Revisa el mensaje de arriba.
endlocal
pause
exit /b 1
