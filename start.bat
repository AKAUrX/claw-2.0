@echo off
setlocal
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0claw_bootstrap.ps1"
if errorlevel 1 (
    echo.
    echo [Error] Claw failed to start. Check .claw\logs for details.
    pause
    exit /b 1
)
