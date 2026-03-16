#!/bin/bash
set -euo pipefail

# ---------------- helpers ----------------
restore_tty() {
  # Restaura la consola por si curses dejó el terminal “raro”
  stty sane 2>/dev/null || true
  tput rmcup 2>/dev/null || true
  tput rs1   2>/dev/null || true
}

kill_group() {
  # kill_group <PID>  → mata todo el grupo (padre + hijos, p.ej. reloader y vite)
  local pid="${1:-}"
  [[ -z "$pid" ]] && return 0
  local pgid
  pgid="$(ps -o pgid= -p "$pid" | tr -d ' ' || true)"
  if [[ -n "$pgid" ]]; then
    kill -TERM -"${pgid}" 2>/dev/null || true
    sleep 0.5
    kill -KILL -"${pgid}" 2>/dev/null || true
  else
    kill -TERM "$pid" 2>/dev/null || true
    sleep 0.5
    kill -KILL "$pid" 2>/dev/null || true
  fi
}

cleanup() {
  echo
  echo "🛑 Apagando procesos (modo síncrono)…"
  [[ -n "${BACKEND_PID:-}"  ]] && kill_group "$BACKEND_PID"
  [[ -n "${FRONTEND_PID:-}" ]] && kill_group "$FRONTEND_PID"
  restore_tty
}
trap cleanup INT TERM EXIT

# ---------------- proyecto ----------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Compilar MJML (ignorar si no hay plantillas)
if [[ -d backend/app/email-templates/src ]]; then
  ( cd backend/app && mjml email-templates/src/*.mjml -o email-templates/build ) || true
fi

# Matar procesos previos por puertos (best-effort)
lsof -ti :8000 | xargs -r kill -9 2>/dev/null || true
lsof -ti :5173 | xargs -r kill -9 2>/dev/null || true
# Matar worker si quedó levantado por script asíncrono
pgrep -f "app.workers.agent_queue_worker" | xargs -r kill -9 2>/dev/null || true

# Activar venv
source venv/bin/activate

# Backend
cd backend
mkdir -p logs
mkdir -p logs/prompts
LOG_FILE="$(pwd)/logs/backend_$(date +'%Y-%m-%d_%H-%M-%S').log"
: > "$LOG_FILE"
echo "📜 Guardando logs del backend en: $LOG_FILE"
# Emparejar logs de prompts con el mismo nombre base
PROMPTS_LOG_FILE="$(pwd)/logs/prompts/$(basename "$LOG_FILE")"

# Lanzar backend en su propio grupo y SIN stdin del TTY
# Nota: LOG_FILE se mantiene para sincronizar el nombre del prompt log con el log principal.
setsid bash -lc 'CHAT_ASYNC_ENABLED=false LOG_PROMPTS_FILE="'"$PROMPTS_LOG_FILE"'" LOG_FILE="" exec uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 >> "'"$LOG_FILE"'" 2>&1' </dev/null &
BACKEND_PID=$!

cd ..

# Ajuste .env
if grep -q "^GENERATE_OPEN_API=" .env; then
  sed -i.bak 's/^GENERATE_OPEN_API=.*/GENERATE_OPEN_API=false/' .env
else
  echo "GENERATE_OPEN_API=false" >> .env
fi
if grep -q "^USE_REACT_BUILD=" .env; then
  sed -i.bak 's/^USE_REACT_BUILD=.*/USE_REACT_BUILD=false/' .env
else
  echo "USE_REACT_BUILD=false" >> .env
fi

# Frontend (Vite) en su propio grupo y SIN stdin
cd frontend
setsid bash -lc 'exec npm run dev >/dev/null 2>&1' </dev/null &
FRONTEND_PID=$!
cd ..

# -------- lnav en PRIMER PLANO (curses) --------
# -t: tail-mode; cuando pulses Ctrl-C o 'q', lnav sale y se dispara el trap (cleanup)
echo "🔍 Abriendo LNAV en modo síncrono (sin worker). Ctrl-C o 'q' para salir…"
lnav -t "$LOG_FILE"

# Si lnav termina, el trap hará cleanup automáticamente
exit 0
