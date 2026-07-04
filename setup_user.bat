@echo off
setlocal
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0claw_bootstrap.ps1" -SetupOnly
if errorlevel 1 (
    echo.
    echo [Error] Setup failed. Check .claw\logs for details.
    pause
    exit /b 1
)

echo.
echo [Done] Setup finished. Run start.bat to open Claw 2.0.
pause
