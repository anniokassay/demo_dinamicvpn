"""Настройки FastAPI и смежных процессов.

Секреты читаются из окружения. В этот файл их не записывают:
скопируйте scripts/server/env.example в scripts/server/.env и заполните локально.
"""
from __future__ import annotations

import json
import os


def _raw(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


DB_host = _raw("DB_HOST", "127.0.0.1")
DB_port = int(_raw("DB_PORT", "5432") or "5432")
DB_user = _raw("DB_USER", "fast_api")
DB_password = _raw("DB_PASSWORD")
DB_database = _raw("DB_DATABASE", "vpn_dwh")

yookassa_account_id = _raw("YOOKASSA_ACCOUNT_ID")
yookassa_key = _raw("YOOKASSA_SECRET_KEY")
bot_api_token = _raw("BOT_API_TOKEN")

remna_api_key = _raw("REMNA_API_KEY")
remna_panel_url = _raw("REMNA_PANEL_URL")
remna_temp_squad_uuid = _raw("REMNA_TEMP_SQUAD_UUID")
vk_bot_token = _raw("VK_BOT_TOKEN")


def _squads() -> dict[str, str]:
    raw = _raw("REMNA_SQUAD_UUIDS")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("REMNA_SQUAD_UUIDS must be a JSON object") from exc
    if not isinstance(data, dict):
        raise RuntimeError("REMNA_SQUAD_UUIDS must be a JSON object")
    return {
        str(key).strip().lower(): str(value).strip()
        for key, value in data.items()
        if str(value).strip()
    }


remna_squad_uuids = _squads()
