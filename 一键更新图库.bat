@echo off
setlocal
cd /d "%~dp0"

echo Starting watch catalog auto-update...
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found in PATH.
    pause
    exit /b 1
)

python scripts\update_gallery.py
if errorlevel 1 (
    echo.
    echo [ERROR] Update failed. Please check the messages above.
    echo.
    pause
    exit /b 1
)

echo.
echo Update completed successfully.
pause
