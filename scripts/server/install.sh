#!/usr/bin/env bash
# Первичная установка на сервере (один раз).
# Использование: bash scripts/server/install.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

cd "$PROJECT_DIR"

if [[ ! -f "$SCRIPT_DIR/.env" ]]; then
  cp "$SCRIPT_DIR/env.example" "$SCRIPT_DIR/.env"
  echo "Создан $SCRIPT_DIR/.env — отредактируйте BOT_API_TOKEN и DB_PASSWORD"
fi

# shellcheck disable=SC1091
source "$SCRIPT_DIR/.env"

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r FastAPI/requirements.txt -r tg_bot/requirements.txt

mkdir -p "$PROJECT_DIR/logs"

echo ""
echo "Установка завершена."
echo "1) Заполните scripts/server/.env (образец: scripts/server/env.example)"
echo "2) Примените SQL из vpn_dwh и локальные параметры из vpn_dwh/vpn/init/settings.example.sql"
echo "3) Запуск: bash scripts/server/run_all.sh"
