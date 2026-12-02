@echo off
REM Run CoinBlock Launcher from source (no build needed). Uses .venv if build_exe.bat created it.
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py %*
) else (
    where pyw >nul 2>nul && (start "" pyw -3 main.py %*) || (start "" pythonw main.py %*)
)
