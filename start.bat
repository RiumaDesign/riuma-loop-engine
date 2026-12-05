@echo off
title Riuma Seamless Video ^& Audio Loop Engine
cd /d "%~dp0"

echo ========================================================
echo    RIUMA SEAMLESS VIDEO ^& AUDIO LOOP ENGINE
echo    Hardware: NVIDIA RTX NVENC Accelerated (CPU Fallback)
echo ========================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Menyiapkan Python Virtual Environment...
    where uv >nul 2>&1
    if %errorlevel%==0 (
        uv venv .venv
        uv pip install -r requirements.txt
    ) else (
        where python >nul 2>&1
        if %errorlevel%==0 (
            python -m venv .venv
            ".venv\Scripts\python.exe" -m pip install -r requirements.txt
        ) else (
            echo [ERROR] Python 3.10+ atau uv tidak ditemukan di PATH.
            pause
            exit /b 1
        )
    )
)

echo [INFO] Membuka browser setelah server aktif...
start /b "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"

echo [INFO] Menjalankan Server Web Dashboard di http://127.0.0.1:8000 ...
".venv\Scripts\python.exe" server.py
pause
