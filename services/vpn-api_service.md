[Unit]
Description=VPN FastAPI service
After=network.target postgresql.service
Wants=postgresql.service
[Service]
Type=simple
User=root
WorkingDirectory=/opt/py_bots/FastAPI
EnvironmentFile=/opt/py_bots/.env
ExecStart=/opt/py_bots/venv/bin/uvicorn fastapi_server:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target

## Webhook YooKassa

Публичный endpoint: `POST /webhook/yookassa` (событие `payment.succeeded`).

1. Проксируйте URL через nginx на `http://127.0.0.1:8000/webhook/yookassa`
2. В личном кабинете ЮKassa укажите этот URL для уведомлений
3. Скопируйте `scripts/server/env.example` в `/opt/py_bots/.env` и задайте `BOT_API_TOKEN` — API шлёт пользователю сообщение в Telegram
4. На БД выполните миграцию `vpn_dwh/vpn/migrations/001_payment_purpose.sql` и функцию `get_payment_by_uuid.sql`