@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================================
echo   BookStore3P - Dung he thong (Windows)
echo ==========================================================
echo.

where docker >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay lenh docker.
    pause
    exit /b 1
)

docker compose down
echo.
echo Da dung toan bo container BookStore3P (du lieu database van duoc giu nguyen).
echo.
pause
exit /b 0
