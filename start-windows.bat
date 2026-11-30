@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================================
echo   BookStore3P - Khoi dong nhanh (Windows One-Click)
echo ==========================================================
echo.

if not exist ".env" goto :create_env
echo [1/4] Da tim thay file cau hinh .env.
goto :check_docker

:create_env
if not exist ".env.example" (
    echo [LOI] Khong tim thay file .env hoac .env.example.
    goto :error_exit
)
powershell -NoProfile -ExecutionPolicy RemoteSigned -File "infra\scripts\generate-env.ps1"
if errorlevel 1 (
    echo [LOI] Khong tao duoc file .env.
    goto :error_exit
)
echo [1/4] Da tao file .env voi mat khau ngau nhien.

:check_docker
set "GATEWAY_PORT=8080"
set "GRAFANA_PORT=3000"
set "PROMETHEUS_PORT=9090"
for /f "tokens=1,2 delims==" %%A in ('findstr /b "GATEWAY_PORT= GRAFANA_PORT= PROMETHEUS_PORT=" ".env"') do (
    if "%%A"=="GATEWAY_PORT" if not "%%B"=="" set "GATEWAY_PORT=%%B"
    if "%%A"=="GRAFANA_PORT" if not "%%B"=="" set "GRAFANA_PORT=%%B"
    if "%%A"=="PROMETHEUS_PORT" if not "%%B"=="" set "PROMETHEUS_PORT=%%B"
)

where docker >nul 2>&1
if errorlevel 1 (
    echo [LOI] Chua cai dat Docker Desktop. Vui long tai tai:
    echo       https://www.docker.com/products/docker-desktop/
    goto :error_exit
)

docker info >nul 2>&1
if not errorlevel 1 goto :docker_ready

echo [2/4] Docker Desktop chua chay. Dang thu khoi dong Docker Desktop...
set "DOCKER_EXE="
if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" set "DOCKER_EXE=C:\Program Files\Docker\Docker\Docker Desktop.exe"
if not defined DOCKER_EXE if exist "%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe" set "DOCKER_EXE=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
if not defined DOCKER_EXE if exist "%LOCALAPPDATA%\Docker\Docker Desktop.exe" set "DOCKER_EXE=%LOCALAPPDATA%\Docker\Docker Desktop.exe"

if not defined DOCKER_EXE (
    echo [LOI] Khong tim thay Docker Desktop. Vui long mo Docker Desktop thu cong roi chay lai.
    goto :error_exit
)

start "" "%DOCKER_EXE%"
set /a RETRIES=0

:wait_docker
timeout /t 2 /nobreak >nul
set /a RETRIES+=1
docker info >nul 2>&1
if not errorlevel 1 goto :docker_ready
if %RETRIES% GEQ 45 (
    echo [LOI] Het thoi gian cho Docker Engine. Vui long kiem tra Docker Desktop roi chay lai.
    goto :error_exit
)
echo       Dang cho Docker Engine khoi dong [%RETRIES%/45]...
goto :wait_docker

:docker_ready
echo [2/4] Docker Engine da san sang.
echo [3/4] Dang build va khoi dong 10 container (lan dau co the mat 1-2 phut)...
docker compose up -d --build --wait
if errorlevel 1 (
    echo [LOI] Khoi dong Docker Compose that bai. Vui long kiem tra log phia tren.
    goto :error_exit
)

echo [4/4] He thong da san sang! Dang mo trinh duyet...
docker compose ps --format "table {{.Name}}\t{{.State}}\t{{.Status}}"
echo.
echo ==========================================================
echo   Trang Web : http://localhost:%GATEWAY_PORT%
echo   Admin     : http://localhost:%GATEWAY_PORT%/admin.html
echo   Swagger   : http://localhost:%GATEWAY_PORT%/docs/catalog
echo   Grafana   : http://localhost:%GRAFANA_PORT%  (user admin)
echo   Prometheus: http://localhost:%PROMETHEUS_PORT%/targets
echo   ------------------------------------------------------
echo   Tai khoan Customer : khachhang@bookstore3p.vn
echo   Tai khoan Admin    : admin@bookstore3p.vn
echo   Mat khau nam trong file .env: SEED_CUSTOMER_PASSWORD, SEED_ADMIN_PASSWORD, GRAFANA_ADMIN_PASSWORD
echo   Muon dung he thong : Chay file stop-windows.bat
echo ==========================================================
start "" "http://localhost:%GATEWAY_PORT%"
echo.
pause
exit /b 0

:error_exit
echo.
pause
exit /b 1
