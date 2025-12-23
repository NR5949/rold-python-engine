@echo off
chcp 65001 > nul
title ROLD Gold Platform - Simple Launcher
color 0A

echo ================================================
echo   STARTING ROLD GOLD PLATFORM v4.1
echo ================================================
echo.

:: Set directories
set BACKEND_DIR=C:\Users\cgrze\Desktop\app gold\Python Engine V_1
set FRONTEND_DIR=C:\Users\cgrze\rold_flutter

:: Check directories
if not exist "%BACKEND_DIR%" (
    echo [ERROR] Backend directory not found
    pause
    exit /b 1
)

if not exist "%FRONTEND_DIR%" (
    echo [ERROR] Frontend directory not found
    pause
    exit /b 1
)

:: Kill existing processes
taskkill /F /IM python.exe /T >nul 2>&1
taskkill /F /IM flutter.exe /T >nul 2>&1
timeout /t 2 /nobreak >nul

:: Start Backend
echo [1/2] Starting Backend API...
cd /d "%BACKEND_DIR%"
start "ROLD Backend" cmd /k "python main_api.py"
echo Waiting 8 seconds for backend to start...
timeout /t 8 /nobreak >nul

:: Start Frontend
echo [2/2] Starting Flutter Frontend...
cd /d "%FRONTEND_DIR%"
start "ROLD Flutter" cmd /k "flutter run -d chrome --web-port 5000 --web-hostname 127.0.0.1"
echo Waiting 10 seconds for frontend to start...
timeout /t 10 /nobreak >nul

echo.
echo ================================================
echo   ROLD PLATFORM IS RUNNING!
echo ================================================
echo.
echo BACKEND:    http://127.0.0.1:8000
echo FRONTEND:   http://127.0.0.1:5000
echo.
echo Press any key to open in browser...
pause >nul

start "" "http://127.0.0.1:8000/docs"
start "" "http://127.0.0.1:5000"

echo.
echo Keep this window open.
pause