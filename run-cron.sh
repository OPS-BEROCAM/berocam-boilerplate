#!/usr/bin/env bash
set -euo pipefail

# 1) Cargar .env si existe
if [ -f .env ]; then
  set -o allexport
  source .env
  set +o allexport
fi

# Flags opcionales por entorno (DEBUG=1 DRY=1)
DEBUG="${DEBUG:-0}"
DRY="${DRY:-0}"

# 2) Dominio (1er arg o env)
DOMINIO="${1:-${CRON_DOMINIO:-}}"
if [ -z "${DOMINIO}" ]; then
  echo "Falta dominio. Uso: ./run-cron.sh <dominio>  (o define CRON_DOMINIO en .env)"
  exit 1
fi

# 3) Construir URL base
BACKEND="${BACKEND_URL:-http://localhost:8000}"
URL="${CRON_ENDPOINT_URL:-${BACKEND}/api/v1/${DOMINIO}/cron/run-daily}"

# 3.1) Añadir query params debug/dry si procede
QS=""
[ "$DEBUG" = "1" ] && QS="${QS:+$QS&}debug=1"
[ "$DRY" = "1" ] && QS="${QS:+$QS&}dry=1"
if [ -n "$QS" ]; then
  if [[ "$URL" == *\?* ]]; then URL="${URL}&${QS}"; else URL="${URL}?${QS}"; fi
fi

# 4) Secreto obligatorio
SECRET="${CRON_SECRET:-}"
if [ -z "$SECRET" ]; then
  echo "Falta CRON_SECRET en el entorno o en .env"
  exit 1
fi

echo "→ POST $URL"
curl -sS -X POST "$URL" -H "X-Cron-Key: $SECRET"
echo
