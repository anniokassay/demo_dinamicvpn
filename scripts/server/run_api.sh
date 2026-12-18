#!/usr/bin/env bash
# Запуск FastAPI.
# Использование: bash scripts/server/run_api.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

set -a
# shellcheck disable=SC1091
source "$SCRIPT_DIR/.env"
set +a

cd "$PROJECT_DIR/FastAPI"
source "$PROJECT_DIR/.venv/bin/activate"

echo "FastAPI: http://127.0.0.1:8000"
exec uvicorn fastapi_server:app --host 127.0.0.1 --port 8000
