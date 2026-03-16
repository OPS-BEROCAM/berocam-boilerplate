#!/bin/bash
set -euo pipefail

# ---------------- helpers ----------------
restore_tty() {
  stty sane 2>/dev/null || true
  tput rmcup 2>/dev/null || true
  tput rs1   2>/dev/null || true
}

kill_group() {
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
  echo "🛑 Apagando procesos (modo asíncrono)…"
  [[ -n "${WORKER_PID:-}"   ]] && kill_group "$WORKER_PID"
  [[ -n "${BACKEND_PID:-}"  ]] && kill_group "$BACKEND_PID"
  [[ -n "${FRONTEND_PID:-}" ]] && kill_group "$FRONTEND_PID"
  restore_tty
}
trap cleanup INT TERM EXIT

# ---------------- proyecto ----------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -d backend/app/email-templates/src ]]; then
  ( cd backend/app && mjml email-templates/src/*.mjml -o email-templates/build ) || true
fi

lsof -ti :8000 | xargs -r kill -9 2>/dev/null || true
lsof -ti :5173 | xargs -r kill -9 2>/dev/null || true
pgrep -f "app.workers.agent_queue_worker" | xargs -r kill -9 2>/dev/null || true

source venv/bin/activate

# Backend
cd backend
mkdir -p logs
mkdir -p logs/prompts
LOG_FILE="$(pwd)/logs/backend_$(date +'%Y-%m-%d_%H-%M-%S').log"
WORKER_LOG_FILE="$(pwd)/logs/worker_$(date +'%Y-%m-%d_%H-%M-%S').log"
: > "$LOG_FILE"
: > "$WORKER_LOG_FILE"
echo "📜 Backend log: $LOG_FILE"
echo "📜 Worker log:  $WORKER_LOG_FILE"

PROMPTS_LOG_FILE="$(pwd)/logs/prompts/$(basename "$LOG_FILE")"

setsid bash -lc 'CHAT_ASYNC_ENABLED=true LOG_PROMPTS_FILE="'"$PROMPTS_LOG_FILE"'" LOG_FILE="" exec uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 >> "'"$LOG_FILE"'" 2>&1' </dev/null &
BACKEND_PID=$!

WORKER_LOG_LEVEL="${WORKER_LOG_LEVEL:-WARNING}"
WORKER_IDLE_LOG_EVERY="${WORKER_IDLE_LOG_EVERY:-10}"
setsid bash -lc 'CHAT_ASYNC_ENABLED=true LOG_LEVEL="'"$WORKER_LOG_LEVEL"'" exec python -m app.workers.agent_queue_worker --idle-log-every "'"$WORKER_IDLE_LOG_EVERY"'" >> "'"$WORKER_LOG_FILE"'" 2>&1' </dev/null &
WORKER_PID=$!

cd ..

# Ajuste .env para frontend dev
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

# Frontend
cd frontend
setsid bash -lc 'exec npm run dev >/dev/null 2>&1' </dev/null &
FRONTEND_PID=$!
cd ..

echo "🔍 Abriendo LNAV en modo asíncrono (backend + worker). Ctrl-C o 'q' para salir…"
lnav -t "$LOG_FILE" "$WORKER_LOG_FILE"

exit 0
