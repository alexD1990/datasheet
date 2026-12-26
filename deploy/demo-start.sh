#!/bin/sh
set -eu

rens_url() {
  val=$(printf '%s' "$1" | tr -d '
' | sed -e 's/^[[:space:]"'"'"']*//' -e 's/[[:space:]"'"'"']*$//')
  case "$val" in
    postgres://*) printf 'postgresql+psycopg://%s' "${val#postgres://}" ;;
    postgresql://*) printf 'postgresql+psycopg://%s' "${val#postgresql://}" ;;
    *) printf '%s' "$val" ;;
  esac
}

if [ -n "${DATASHEET_METADATA_URL:-}" ]; then
  export DATASHEET_METADATA_URL="$(rens_url "$DATASHEET_METADATA_URL")"
fi
if [ -n "${DATASHEET_VAREHUS_URL:-}" ]; then
  export DATASHEET_VAREHUS_URL="$(rens_url "$DATASHEET_VAREHUS_URL")"
fi

if [ "${DATASHEET_DEMO_AUTO_INIT:-0}" = "1" ]; then
  python /srv/demo-init/demo_init.py
fi

exec uvicorn --factory app.main:lag_app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
