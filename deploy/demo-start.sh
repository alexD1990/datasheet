#!/bin/sh
set -eu

# Normaliser Neon/Render postgresql:// eller postgres:// til postgresql+psycopg:// for SQLAlchemy.
case "${DATASHEET_METADATA_URL:-}" in
  postgres://*) export DATASHEET_METADATA_URL="postgresql+psycopg://${DATASHEET_METADATA_URL#postgres://}" ;;
  postgresql://*) export DATASHEET_METADATA_URL="postgresql+psycopg://${DATASHEET_METADATA_URL#postgresql://}" ;;
esac
case "${DATASHEET_VAREHUS_URL:-}" in
  postgres://*) export DATASHEET_VAREHUS_URL="postgresql+psycopg://${DATASHEET_VAREHUS_URL#postgres://}" ;;
  postgresql://*) export DATASHEET_VAREHUS_URL="postgresql+psycopg://${DATASHEET_VAREHUS_URL#postgresql://}" ;;
esac

if [ "${DATASHEET_DEMO_AUTO_INIT:-0}" = "1" ]; then
  python /srv/demo-init/demo_init.py
fi

exec uvicorn --factory app.main:lag_app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
