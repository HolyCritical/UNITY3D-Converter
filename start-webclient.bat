@echo off
rem Open the converter in the browser. Drop a pack on this file to load it.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    set "NOPAUSE=1"
    call "%~dp0install-dependencies.bat"
    if errorlevel 1 pause & exit /b 1
)

".venv\Scripts\python.exe" -m u3dconv.web %1
if errorlevel 1 pause
