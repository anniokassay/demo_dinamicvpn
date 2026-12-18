"""Настройки Telegram-бота. Токен берётся из окружения, не из репозитория."""
import os

bot_API_TOKEN = os.environ.get("BOT_API_TOKEN", "").strip()
API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:8000").strip().rstrip("/")
