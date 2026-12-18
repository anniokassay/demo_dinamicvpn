#!/usr/bin/env bash
# Остановка API и бота.
# Использование: bash scripts/server/stop.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

stop_pid_file() {
  local name="$1"
  local pid_file="$PROJECT_DIR/logs/${name}.pid"
  if [[ -f "$pid_file" ]]; then
    local pid
    pid="$(cat "$pid_file")"
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "Остановлен $name (PID $pid)"
    fi
    rm -f "$pid_file"
  fi
}

stop_pid_file "api"
stop_pid_file "bot"

pkill -f "uvicorn fastapi_server:app" 2>/dev/null || true
pkill -f "dinamic_vpn_bot.py" 2>/dev/null || true

echo "Готово."
