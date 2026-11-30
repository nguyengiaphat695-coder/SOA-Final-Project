#!/usr/bin/env bash
set -u

export PATH="/usr/local/bin:/opt/homebrew/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
cd "$(cd "$(dirname "$0")" && pwd)" || exit 1

echo "=========================================================="
echo "  BookStore3P - Khoi dong nhanh (macOS One-Click)"
echo "=========================================================="
echo ""

if [ ! -f ".env" ]; then
  if [ -f ".env.example" ]; then
    if ! bash "infra/scripts/generate-env.sh"; then
      echo "[LOI] Khong tao duoc file .env."
      read -r -p "Nhan Enter de dong..."
      exit 1
    fi
    echo "[1/4] Da tao file .env voi mat khau ngau nhien."
  else
    echo "[LOI] Khong tim thay file .env hoac .env.example."
    read -r -p "Nhan Enter de dong..."
    exit 1
  fi
else
  echo "[1/4] Da tim thay file cau hinh .env."
fi

GATEWAY_PORT="8080"
GRAFANA_PORT="3000"
PROMETHEUS_PORT="9090"
while IFS="=" read -r k v || [ -n "$k" ]; do
  v=$(printf '%s' "$v" | tr -d '\r')
  case "$k" in
    GATEWAY_PORT) [ -n "$v" ] && GATEWAY_PORT="$v" ;;
    GRAFANA_PORT) [ -n "$v" ] && GRAFANA_PORT="$v" ;;
    PROMETHEUS_PORT) [ -n "$v" ] && PROMETHEUS_PORT="$v" ;;
  esac
done < ".env"

if ! command -v docker >/dev/null 2>&1; then
  echo "[LOI] Chua cai dat Docker Desktop. Vui long tai tai:"
  echo "      https://www.docker.com/products/docker-desktop/"
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "[2/4] Docker Desktop chua chay. Dang thu khoi dong Docker Desktop..."
  if [ -d "/Applications/Docker.app" ]; then
    open -a Docker
    retries=0
    until docker info >/dev/null 2>&1; do
      retries=$((retries + 1))
      if [ "$retries" -ge 45 ]; then
        echo "[LOI] Het thoi gian cho Docker Engine. Vui long kiem tra Docker Desktop roi chay lai."
        read -r -p "Nhan Enter de dong..."
        exit 1
      fi
      echo "      Dang cho Docker Engine khoi dong [$retries/45]..."
      sleep 2
    done
  else
    echo "[LOI] Khong tim thay /Applications/Docker.app. Vui long mo Docker Desktop roi chay lai."
    read -r -p "Nhan Enter de dong..."
    exit 1
  fi
fi

echo "[2/4] Docker Engine da san sang."
echo "[3/4] Dang build va khoi dong 10 container (lan dau co the mat 1-2 phut)..."
if ! docker compose up -d --build --wait; then
  echo "[LOI] Khoi dong Docker Compose that bai. Vui long xem log phia tren."
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

echo "[4/4] He thong da san sang! Dang mo trinh duyet..."
docker compose ps --format "table {{.Name}}\t{{.State}}\t{{.Status}}"
echo ""
echo "=========================================================="
echo "  Trang Web : http://localhost:${GATEWAY_PORT}"
echo "  Admin     : http://localhost:${GATEWAY_PORT}/admin.html"
echo "  Swagger   : http://localhost:${GATEWAY_PORT}/docs/catalog"
echo "  Grafana   : http://localhost:${GRAFANA_PORT}  (user admin)"
echo "  Prometheus: http://localhost:${PROMETHEUS_PORT}/targets"
echo "  ------------------------------------------------------"
echo "  Tai khoan Customer : khachhang@bookstore3p.vn"
echo "  Tai khoan Admin    : admin@bookstore3p.vn"
echo "  Mat khau nam trong file .env: SEED_CUSTOMER_PASSWORD, SEED_ADMIN_PASSWORD, GRAFANA_ADMIN_PASSWORD"
echo "  Muon dung he thong : Chay file stop-mac.command"
echo "=========================================================="
open "http://localhost:${GATEWAY_PORT}" || true
echo ""
read -r -p "Nhan Enter de dong cua so..."
