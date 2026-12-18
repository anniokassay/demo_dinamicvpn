[Unit]
Description=VPN Telegram bot
After=network.target vpn-api.service
Wants=vpn-api.service
[Service]
Type=simple
User=root
WorkingDirectory=/opt/py_bots/TgBot
EnvironmentFile=/opt/py_bots/.env
ExecStart=/opt/py_bots/venv/bin/python dinamic_vpn.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target