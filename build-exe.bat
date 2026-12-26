@echo off
rem Build dist\UNITY3D-Converter.exe, a single file that needs no Python.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    set "NOPAUSE=1"
    call "%~dp0install-dependencies.bat"
    if errorlevel 1 exit /b 1
)

".venv\Scripts\python.exe" -m pip install --quiet pyinstaller==6.22.3 || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --console ^
    --name UNITY3D-Converter --paths . --specpath build ^
    --add-data "%~dp0u3dconv\webui.html;u3dconv" ^
    --collect-all u3dconv --hidden-import u3dconv.pyarmor_runtime_000000 ^
    --collect-submodules UnityPy --collect-data UnityPy --collect-all astc_encoder ^
    --collect-data tpk_ar --collect-data archspec ^
    --hidden-import PIL --hidden-import PIL.Image --hidden-import flask --hidden-import werkzeug ^
    --hidden-import lz4 --hidden-import lz4.block --hidden-import texture2ddecoder --hidden-import etcpak ^
    --hidden-import tpk_ar --hidden-import fmod_toolkit --hidden-import pyfmodex ^
    --add-binary "%~dp0.venv\Lib\site-packages\fmod_toolkit\libfmod\Windows\x64\fmod.dll;fmod_toolkit\libfmod\Windows\x64" ^
    --exclude-module tkinter --exclude-module setuptools ^
    launcher.py || exit /b 1

rem A missing module only shows when the exe runs.
"dist\UNITY3D-Converter.exe" --version || exit /b 1

echo.
echo   Built dist\UNITY3D-Converter.exe
