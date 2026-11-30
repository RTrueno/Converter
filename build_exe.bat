@echo off
cd /d "%~dp0"

set PY=python
where python >nul 2>nul || set PY=py

echo === Installing dependencies ===
%PY% -m pip install --upgrade pyinstaller python-docx pypdf reportlab pillow openpyxl xlrd
if errorlevel 1 goto fail

echo === Building Converter.exe ===
%PY% -m PyInstaller --noconsole --onefile --clean --name Converter app.py
if errorlevel 1 goto fail

echo.
echo Done: dist\Converter.exe
pause
exit /b 0

:fail
echo.
echo Build failed. Make sure Python 3.9+ is installed (with tcl/tk) and you are online.
pause
exit /b 1
