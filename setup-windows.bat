@echo off
setlocal
cd /d "%~dp0"
echo This creates a local virtual environment and downloads pypdf from PyPI.
where py >nul 2>nul
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Setup complete. Run start-windows.bat.
pause
exit /b 0
:failed
echo Setup failed. Install Python 3.11+ and try again.
pause
exit /b 1
