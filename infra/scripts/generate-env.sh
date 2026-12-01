#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
template="$root/.env.example"
output="${1:-$root/.env}"

if [ -e "$output" ]; then
  echo "[env] File already exists, kept unchanged: $output"
  exit 0
fi

random_hex() {
  od -An -N "$1" -tx1 /dev/urandom | tr -d ' \n'
}

umask 077
partial="$output.tmp"
trap 'rm -f "$partial"' EXIT
: > "$partial"
filled=0

while IFS= read -r line || [ -n "$line" ]; do
  line="${line%$'\r'}"
  size=0
  case "$line" in
    POSTGRES_PASSWORD=|AUTH_DB_PASSWORD=|CATALOG_DB_PASSWORD=|ORDER_DB_PASSWORD=|SHIPPING_DB_PASSWORD=|PAYMENT_DB_PASSWORD=|NOTIFICATION_DB_PASSWORD=) size=24 ;;
    JWT_SECRET_KEY=) size=48 ;;
    INTERNAL_SERVICE_TOKEN=) size=32 ;;
    SEED_ADMIN_PASSWORD=|SEED_CUSTOMER_PASSWORD=|GRAFANA_ADMIN_PASSWORD=) size=10 ;;
  esac
  if [ "$size" -gt 0 ]; then
    line="$line$(random_hex "$size")"
    filled=$((filled + 1))
  fi
  printf '%s\n' "$line" >> "$partial"
done < "$template"

if [ "$filled" -ne 12 ]; then
  echo "[env] ERROR: expected 12 empty secret entries in .env.example, found $filled" >&2
  exit 1
fi

mv "$partial" "$output"
echo "[env] Created with random passwords: $output"
