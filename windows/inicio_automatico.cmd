@echo off
rem Inicio automatico del monitor en Windows 11 (OPCIONAL segun el enunciado).
rem Crea un script en la carpeta "Inicio" del usuario que ejecuta "monitor.py start"
rem al iniciar sesion. No requiere permisos de administrador.
rem   windows\inicio_automatico.cmd instalar
rem   windows\inicio_automatico.cmd quitar
set "ARRANQUE=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\sya-monitor.cmd"
for %%I in ("%~dp0..") do set "PROYECTO=%%~fI"

if /I "%~1"=="quitar" (
    del "%ARRANQUE%" && echo Inicio automatico quitado.
    goto :eof
)
if /I not "%~1"=="instalar" (
    echo Uso: %~nx0 instalar ^| quitar
    goto :eof
)
rem pythonw.exe = Python sin ventana de consola.
> "%ARRANQUE%" echo @start "" "%PROYECTO%\.venv\Scripts\pythonw.exe" "%PROYECTO%\monitor.py" start
echo Inicio automatico instalado en: %ARRANQUE%
