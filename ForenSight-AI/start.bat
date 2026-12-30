@echo off
title ForenSight AI Launcher
echo ========================================================
echo   ForenSight AI — Digital Forensics Investigation MVP
echo   Preserve Evidence. Explain Findings.
echo ========================================================
echo.

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "FRONTEND=%ROOT%frontend"

if not exist "%BACKEND%\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at:
    echo   %BACKEND%\.venv
    echo Please run the installation steps in README.md first.
    pause
    exit /b 1
)

if not exist "%FRONTEND%\node_modules" (
    echo [ERROR] Frontend node_modules not found at:
    echo   %FRONTEND%\node_modules
    echo Please run "npm install" inside the frontend folder first.
    pause
    exit /b 1
)

echo [1/2] Starting ForenSight AI Backend (http://127.0.0.1:8000)...
start "ForenSight AI Backend" cmd /k "cd /d ""%BACKEND%"" && .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000"

echo [2/2] Starting ForenSight AI Frontend (http://127.0.0.1:5173)...
start "ForenSight AI Frontend" cmd /k "cd /d ""%FRONTEND%"" && npm run dev -- --host 127.0.0.1 --port 5173"

echo.
echo Both services are launching in separate terminal windows.
echo Open your browser at: http://127.0.0.1:5173
echo.
timeout /t 3 >nul
start http://127.0.0.1:5173
