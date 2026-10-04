@echo off
rem Doble clic para compilar. Acepta los mismos parametros que build.ps1, por ejemplo:
rem   build.cmd -Renderer Soft
rem   build.cmd -GameDir "C:\Juegos\Carnivores 2" -Run
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" %*
if errorlevel 1 pause
