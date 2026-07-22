#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/.venv/bin/python3"
PORT="${CLAUDE_DASHBOARD_PORT:-4899}"
LOG="$ROOT/dashboard/logs/dashboard-server.log"
RESTART="${1:-}"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  PYTHON="$HOME/.local/mlx-server/bin/python3"
fi

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  PYTHON="/opt/homebrew/bin/python3.12"
fi

if [[ "$RESTART" == "--restart" ]]; then
  EXISTING_PID="$(/usr/sbin/lsof -nP -t -i "tcp:$PORT" -sTCP:LISTEN 2>/dev/null | head -n 1 || true)"
  if [[ -n "$EXISTING_PID" ]]; then
    EXISTING_COMMAND="$(/bin/ps -p "$EXISTING_PID" -o command= 2>/dev/null || true)"
    EXISTING_CWD="$(/usr/sbin/lsof -a -p "$EXISTING_PID" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1)"
    if [[ "$EXISTING_COMMAND" != *"$ROOT/dashboard/server.py"* ]] && ! [[ "$EXISTING_CWD" == "$ROOT" && "$EXISTING_COMMAND" == *"dashboard/server.py"* ]]; then
      echo "Port $PORT is owned by another process; refusing to stop it." >&2
      exit 1
    fi
    /bin/kill "$EXISTING_PID"
    for _ in {1..20}; do
      /usr/sbin/lsof -i "tcp:$PORT" >/dev/null 2>&1 || break
      sleep 0.1
    done
  fi
fi

if ! /usr/sbin/lsof -i "tcp:$PORT" >/dev/null 2>&1; then
  mkdir -p "$ROOT/dashboard/logs"
  /usr/bin/screen -dmS claude-stack-dashboard /bin/bash -lc \
    "cd '$ROOT' && CLAUDE_DASHBOARD_HOST=0.0.0.0 '$PYTHON' '$ROOT/dashboard/server.py' >> '$LOG' 2>&1"
fi

sleep 1
open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true
