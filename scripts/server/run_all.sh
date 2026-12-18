#!/usr/bin/env bash
# Запуск API и бота в фоне (для теста).
# Использование: bash scripts/server/run_all.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

mkdir -p "$PROJECT_DIR/logs"

bash "$SCRIPT_DIR/stop.sh" 2>/dev/null || true

nohup bash "$SCRIPT_DIR/run_api.sh" > "$PROJECT_DIR/logs/api.log" 2>&1 &
echo $! > "$PROJECT_DIR/logs/api.pid"
echo "API PID: $(cat "$PROJECT_DIR/logs/api.pid")"

sleep 2

if curl -sf "http://127.0.0.1:8000/subscribe/get_tariff_info" > /dev/null; then
  echo "API отвечает OK"
else
  echo "API не отвечает — смотрите logs/api.log"
  tail -n 20 "$PROJECT_DIR/logs/api.log" || true
  exit 1
fi

nohup bash "$SCRIPT_DIR/run_bot.sh" > "$PROJECT_DIR/logs/bot.log" 2>&1 &
echo $! > "$PROJECT_DIR/logs/bot.pid"
echo "Bot PID: $(cat "$PROJECT_DIR/logs/bot.pid")"

echo ""
echo "Логи:"
echo "  tail -f $PROJECT_DIR/logs/api.log"
echo "  tail -f $PROJECT_DIR/logs/bot.log"
echo ""
echo "Остановка: bash scripts/server/stop.sh"
