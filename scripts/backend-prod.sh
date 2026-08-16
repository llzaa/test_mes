#!/usr/bin/env bash
set -euo pipefail

cd /workspace/backend

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.prod}"

is_truthy() {
  case "${1:-}" in
    1|true|TRUE|True|yes|YES|on|ON)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

if is_truthy "${DJANGO_RUN_MIGRATIONS:-true}"; then
  uv run python manage.py migrate --noinput
fi

# Idempotent system-catalog bootstrap (auth groups, units of measure,
# nomenclature kinds, operations, posady). Safe to run on every boot;
# disable with DJANGO_RUN_BOOTSTRAP=false to manage these manually.
if is_truthy "${DJANGO_RUN_BOOTSTRAP:-true}"; then
  uv run python manage.py bootstrap_system
fi

if is_truthy "${DJANGO_COLLECTSTATIC:-true}"; then
  uv run python manage.py collectstatic --noinput
fi

# Auto-seed real Козівка project (off by default; opt-in via env).
# Uses repo-shipped artefacts at project_example/Козівка_20.05.2026/.
# DJANGO_KOZIVKA_FAST=true skips PDF/DXF copy for faster boot (~30s).
#
# --skip-if-exists, never --wipe: a container restart is not a decision to
# throw the project away. This used to wipe on every boot, which meant any
# restart destroyed the parts, marks, BOM, documents and stock of an actual
# working project. Seeding fills an empty database and gets out of the way.
# To re-seed deliberately, run seed_kozivka --wipe by hand.
if is_truthy "${DJANGO_AUTO_SEED_KOZIVKA:-false}"; then
  KOZIVKA_FLAGS="--skip-if-exists"
  if is_truthy "${DJANGO_KOZIVKA_FAST:-false}"; then
    KOZIVKA_FLAGS="$KOZIVKA_FLAGS --skip-pdfs --skip-dxfs"
  fi
  uv run python manage.py seed_kozivka $KOZIVKA_FLAGS \
    ${DJANGO_KOZIVKA_JSON_PATH:+--json-path "${DJANGO_KOZIVKA_JSON_PATH}"} \
    ${DJANGO_KOZIVKA_SOURCE_DIR:+--source-dir "${DJANGO_KOZIVKA_SOURCE_DIR}"}
fi

exec uv run gunicorn config.wsgi:application --bind 0.0.0.0:8000
