#!/usr/bin/env bash
set -u

export PATH="/usr/local/bin:/opt/homebrew/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"
cd "$(cd "$(dirname "$0")" && pwd)" || exit 1

echo "=========================================================="
echo "  BookStore3P - Dung he thong (macOS)"
echo "=========================================================="
echo ""

if ! command -v docker >/dev/null 2>&1; then
  echo "[LOI] Khong tim thay lenh docker."
  read -r -p "Nhan Enter de dong..."
  exit 1
fi

docker compose down
echo ""
echo "Da dung toan bo container BookStore3P (du lieu database van duoc giu nguyen)."
echo ""
read -r -p "Nhan Enter de dong cua so..."
