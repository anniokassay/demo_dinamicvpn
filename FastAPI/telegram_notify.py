"""Отправка уведомлений пользователю в Telegram из FastAPI (webhook YooKassa)."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from payment_processing import PaymentResult

logger = logging.getLogger(__name__)

DISPLAY_TZ = ZoneInfo("Europe/Moscow")
_TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
_REQUEST_TIMEOUT = httpx.Timeout(15.0)
_COPY_TEXT_LIMIT = 256
_COPY_LINK_BUTTON = "Скопировать ссылку"


def _bot_token() -> str:
    try:
        from dwh_config import bot_api_token
    except ImportError:
        bot_api_token = ""
    return bot_api_token or os.environ.get("BOT_API_TOKEN", "")


def _escape_html(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _subscription_link_block(url: str) -> str:
    text = url.strip()
    lines = [
        "<b>Ссылка на подписку</b>",
        f"<pre>{_escape_html(text)}</pre>",
    ]
    if 0 < len(text) <= _COPY_TEXT_LIMIT:
        lines.append(f"Нажмите «{_COPY_LINK_BUTTON}» — она скопируется целиком.")
    return "\n".join(lines)


def _copy_link_button(url: str) -> dict[str, Any] | None:
    text = url.strip()
    if not text or len(text) > _COPY_TEXT_LIMIT:
        return None
    return {
        "text": _COPY_LINK_BUTTON,
        "copy_text": {"text": text},
        "style": "primary",
    }


def _format_expire_ts(expire_ts: str | None) -> str:
    if not expire_ts:
        return "—"
    normalized = expire_ts.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return expire_ts
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(DISPLAY_TZ).strftime("%d.%m.%Y %H:%M")


def _build_success_message(result: PaymentResult) -> tuple[str, dict[str, Any] | None]:
    payload = result.payload
    if result.purpose == 1 and isinstance(payload, str) and payload:
        text = (
            "✅ Оплата успешна!\nНаслаждайтесь подпиской\n\n"
            f"{_subscription_link_block(payload)}"
        )
        rows: list[list[dict[str, Any]]] = []
        copy_button = _copy_link_button(payload)
        if copy_button:
            rows.append([copy_button])
        rows.append([{"text": "Инструкция по установке", "callback_data": "menu:instruction"}])
        rows.append([{"text": "В начало", "callback_data": "menu:main"}])
        return text, {"inline_keyboard": rows}
    if result.purpose == 2 and isinstance(payload, dict):
        expire_text = _format_expire_ts(payload.get("expire_ts"))
        text = (
            "✅ Оплата успешна!\n"
            f"Баланс пополнен, подписка продлена до {expire_text}."
        )
        subscribe_url = payload.get("subscribe_url")
        rows: list[list[dict[str, Any]]] = []
        if isinstance(subscribe_url, str) and subscribe_url.strip():
            text += f"\n\n{_subscription_link_block(subscribe_url)}"
            copy_button = _copy_link_button(subscribe_url)
            if copy_button:
                rows.append([copy_button])
        rows.append([{"text": "В начало", "callback_data": "menu:main"}])
        return text, {"inline_keyboard": rows}
    if result.purpose == 3 and isinstance(payload, dict):
        text = (
            "✅ Оплата успешна!\n"
            f"Лимит устройств увеличен до {payload.get('device_limit', '—')}."
        )
        markup = {
            "inline_keyboard": [[{"text": "В начало", "callback_data": "menu:main"}]]
        }
        return text, markup
    return "✅ Оплата успешна!", None


async def notify_payment_success(
    telegram_id: int,
    result: PaymentResult,
) -> bool:
    token = _bot_token()
    if not token:
        logger.error("BOT_API_TOKEN не задан — уведомление не отправлено")
        return False
    if result.already_processed:
        return False

    text, reply_markup = _build_success_message(result)
    body: dict[str, Any] = {
        "chat_id": telegram_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        body["reply_markup"] = reply_markup

    url = _TELEGRAM_API.format(token=token)
    try:
        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
            response = await client.post(url, json=body)
            response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.exception("Не удалось отправить уведомление в Telegram %s: %s", telegram_id, exc)
        return False
    return True
