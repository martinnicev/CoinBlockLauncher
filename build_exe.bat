@echo off
REM ==========================================================================
REM  MarioHub - one-click build for Windows 10/11
REM
REM  Double-click to build a single-file MarioHub.exe (default), or run
REM      build_exe.bat folder
REM  for a portable folder build (faster start-up, easier antivirus scans).
REM
REM  Bundled INSIDE the exe (read-only): ui\, the DEFAULT manifest
REM  (as default_manifest\games_manifest.json) and the data-folder README.txt
REM  files (as default_data\...). On first start MarioHub.exe copies the
REM  default manifest out and creates manifest\, native_ports\, emulators\
REM  and user_files\ NEXT TO ITSELF, so players only need MarioHub.exe.
REM  Those data folders are never packed into the exe and never overwritten,
REM  so replacing/updating the exe keeps saves, settings and linked files.
REM ==========================================================================
setlocal EnableExtensions
cd /d "%~dp0"
title MarioHub build

set "MODE=onefile"
if /i "%~1"=="folder" set "MODE=onedir"

REM ---- find Python 3.10+ (64-bit) ------------------------------------------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [X] Python was not found. Install Python 3.10-3.13 64-bit from python.org
    echo     and tick "Add python.exe to PATH", then run this again.
    pause
    exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
    echo [X] Python 3.10 or newer is required.
    pause
    exit /b 1
)

REM ---- isolated build environment -------------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment .venv ...
    %PY% -m venv .venv || goto :fail
)
set "VPY=.venv\Scripts\python.exe"

echo [*] Installing requirements ...
"%VPY%" -m pip install --upgrade pip >nul
"%VPY%" -m pip install -r requirements.txt || goto :fail

echo [*] Running self-tests ...
"%VPY%" -m unittest discover -s tests -q
if errorlevel 1 (
    echo [!] Tests failed - building anyway, but please report the output above.
)

REM ---- the default manifest must exist before it can be bundled ------------
if not exist "manifest\games_manifest.json" (
    echo [*] Generating the default manifest ...
    "%VPY%" tools\generate_manifest.py || goto :fail
)

REM ---- PyInstaller ------------------------------------------------------------
echo [*] Building MarioHub.exe (%MODE%) ...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

set "ICON_ARG="
if exist "assets\mariohub.ico" set "ICON_ARG=--icon assets\mariohub.ico"

"%VPY%" -m PyInstaller main.py ^
    --name MarioHub ^
    --%MODE% ^
    --noconsole ^
    --noconfirm ^
    --clean ^
    --add-data "ui;ui" ^
    --add-data "manifest\games_manifest.json;default_manifest" ^
    --add-data "emulators\README.txt;default_data\emulators" ^
    --add-data "native_ports\README.txt;default_data\native_ports" ^
    --add-data "user_files\README.txt;default_data\user_files" ^
    --collect-submodules webview ^
    %ICON_ARG% || goto :fail

REM ---- place the result next to the data folders ----------------------------
if /i "%MODE%"=="onefile" (
    copy /y "dist\MarioHub.exe" "MarioHub.exe" >nul || goto :fail
    echo.
    echo [OK] Built %CD%\MarioHub.exe
    echo      To share it, hand out dist\MarioHub.exe on its own: it creates its
    echo      data folders next to itself on first start.
) else (
    if exist "MarioHub_app" rmdir /s /q "MarioHub_app"
    xcopy /e /i /q /y "dist\MarioHub" "MarioHub_app" >nul || goto :fail
    > "MarioHub.bat" echo @start "" "%%~dp0MarioHub_app\MarioHub.exe"
    echo.
    echo [OK] Built %CD%\MarioHub_app\MarioHub.exe  ^(start it with MarioHub.bat^)
    echo      Your data folders stay here, next to MarioHub_app\.
)
echo.
echo Next: start MarioHub.exe and follow the welcome wizard (Emulators ^& Ports),
echo then drag your own game dumps onto the cards.
pause
exit /b 0

:fail
echo.
echo [X] Build failed. Scroll up for the first error.
pause
exit /b 1
