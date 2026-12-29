@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating Python environment...
    python -m venv .venv
    if errorlevel 1 goto failed
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" robail.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Could not start Robail. Check Python and your internet connection.
pause
exit /b 1
