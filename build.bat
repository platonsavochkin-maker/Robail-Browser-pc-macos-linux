@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run start.bat once to create the environment.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed --name Robail --icon robail.ico --add-data "robail_logo.png;." robail.py
if errorlevel 1 exit /b 1
echo Build: dist\Robail.exe
pause
