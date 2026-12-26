@echo off
rem Create .venv and install what u3dconv needs. Only for running from source;
rem UNITY3D-Converter.exe needs none of this.
rem
rem The shipped build is obfuscated with PyArmor, and its runtime loads on
rem CPython 3.13 only, so this installer requires Python 3.13 exactly.
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>&1 && (
    py -3.13 -c "import sys" >nul 2>&1 && set "PY=py -3.13"
)
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo.
    echo   [x] Python 3.13 was not found.
    echo       This build needs Python 3.13 exactly; newer versions cannot load
    echo       its runtime. Install 3.13 from https://www.python.org/downloads/
    echo       and tick "Add python.exe to PATH" during setup.
    echo.
    pause
    exit /b 1
)

rem A .venv made by another Python cannot load the runtime, so rebuild it.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else 1)" >nul 2>&1
    if errorlevel 1 rmdir /s /q ".venv"
)
if not exist ".venv\Scripts\python.exe" (
    echo   Creating .venv ...
    %PY% -m venv .venv || goto failed
)

echo   Installing dependencies, this may take a few minutes ...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto failed
".venv\Scripts\python.exe" -m u3dconv --version || goto failed

echo.
echo   Done. Start the app with start-webclient.bat
echo.
if not defined NOPAUSE pause
exit /b 0

:failed
echo.
echo   [x] Setup failed. The error is shown above.
echo.
if not defined NOPAUSE pause
exit /b 1
