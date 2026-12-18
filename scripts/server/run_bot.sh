#!/usr/bin/env bash
# Запуск Telegram-бота.
# Использование: bash scripts/server/run_bot.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

set -a
# shellcheck disable=SC1091
source "$SCRIPT_DIR/.env"
set +a

if [[ -z "${BOT_API_TOKEN:-}" || "$BOT_API_TOKEN" == "your_bot_token_here" ]]; then
  echo "Задайте BOT_API_TOKEN в scripts/server/.env"
  exit 1
fi

cd "$PROJECT_DIR/tg_bot"
source "$PROJECT_DIR/.venv/bin/activate"

export API_BASE_URL="${API_BASE_URL:-http://127.0.0.1:8000}"

echo "Бот → API: $API_BASE_URL"
exec python dinamic_vpn.py
