@echo off
chcp 65001 >nul
cd /d "%~dp0"

python scripts\update_gallery.py
if errorlevel 1 (
    echo.
    echo [错误] 更新过程中出现异常，请检查上方提示信息。
)

echo.
pause
