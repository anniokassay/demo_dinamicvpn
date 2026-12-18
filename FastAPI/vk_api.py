"""VK-бот сообщества: выдача временных подписок через Bots Long Poll.

Запуск:
    python vk_api.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone

import asyncpg
import httpx

from dwh_config import (
    DB_database,
    DB_host,
    DB_password,
    DB_port,
    DB_user,
    vk_bot_token,
)
from remna_api import RemnaApiError, TEMP_SQUAD_UUID, acreate_temp_user

logger = logging.getLogger("vk_bot")

VK_API_VERSION = "5.199"
VK_API_URL = "https://api.vk.com/method/"
TEMP_MINUTES = 60
TEMP_DEVICE_LIMIT = 1
BUTTON_LABEL = "Получить временную подписку"
BUTTON_PAYLOAD = {"cmd": "temp_sub"}
VIDEO_GUIDE_URL = "https://vk.ru/clip34796136_456239997?c=1"
LIMIT_MESSAGE = "Ваш лимит на сегодня исчерпан\n""Оформите полный доступ у нас:\n""https://t.me/dinamic_vpn_bot"
WELCOME_MESSAGE = (
    "Нажмите кнопку ниже, чтобы получить временную подписку на 1 час.\n"
    "Выдача доступна один раз в сутки."
)
KEYBOARD = json.dumps(
    {
        "one_time": False,
        "buttons": [
            [
                {
                    "action": {
                        "type": "text",
                        "label": BUTTON_LABEL,
                        "payload": json.dumps(BUTTON_PAYLOAD, ensure_ascii=False),
                    },
                    "color": "positive",
                }
            ]
        ],
    },
    ensure_ascii=False,
)


class VkApiError(Exception):
    def __init__(self, method: str, error: dict) -> None:
        self.method = method
        self.error = error
        super().__init__(f"VK {method} error {error.get('error_code')}: {error.get('error_msg')}")


async def vk_call(client: httpx.AsyncClient, method: str, **params) -> dict | list | int:
    payload = {
        "access_token": vk_bot_token,
        "v": VK_API_VERSION,
        **params,
    }
    response = await client.post(f"{VK_API_URL}{method}", data=payload)
    response.raise_for_status()
    body = response.json()
    if "error" in body:
        raise VkApiError(method, body["error"])
    return body["response"]


def _group_id_from_get_by_id(response: dict | list) -> int:
    if isinstance(response, list) and response:
        return int(response[0]["id"])
    if isinstance(response, dict):
        groups = response.get("groups") or []
        if groups:
            return int(groups[0]["id"])
    raise RuntimeError(f"Unexpected groups.getById response: {response!r}")


def is_temp_request(message: dict) -> bool:
    raw_payload = message.get("payload")
    if raw_payload:
        try:
            payload = json.loads(raw_payload)
        except (TypeError, json.JSONDecodeError):
            payload = None
        if isinstance(payload, dict) and payload.get("cmd") == BUTTON_PAYLOAD["cmd"]:
            return True
    text = (message.get("text") or "").strip()
    return text == BUTTON_LABEL


async def send_message(
    client: httpx.AsyncClient,
    peer_id: int,
    text: str,
) -> None:
    await vk_call(
        client,
        "messages.send",
        peer_id=peer_id,
        message=text,
        random_id=random.randint(1, 2_147_483_647),
        keyboard=KEYBOARD,
        dont_parse_links=0,
    )


async def issue_temp_subscription(pool: asyncpg.Pool, vk_user_id: int) -> str:
    async with pool.acquire() as conn:
        allowed = await conn.fetchval("SELECT vpn.can_issue_temp_vk($1::bigint)", vk_user_id)
    if not allowed:
        return LIMIT_MESSAGE

    username = f"temp_user{uuid.uuid4().hex[:20]}"
    expire_dt = datetime.now(timezone.utc) + timedelta(minutes=TEMP_MINUTES)
    expire_ts = expire_dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    remna_user = await acreate_temp_user(
        username=username,
        device_limit=TEMP_DEVICE_LIMIT,
        expire_ts=expire_ts,
        squad_uuid=TEMP_SQUAD_UUID,
    )

    async with pool.acquire() as conn:
        await conn.fetchval(
            "SELECT vpn.log_temp_user($1, $2, $3, $4, $5::inet, $6::bigint)",
            username,
            remna_user["user_id"],
            remna_user["subscribe_url"],
            expire_dt,
            None,
            vk_user_id,
        )

    return (
        "Ваша временная подписка на 1 час:\n"
        f"{remna_user['subscribe_url']}\n\n"
        f"Видео-инструкция: {VIDEO_GUIDE_URL}\n"
        "Оформите полный доступ у нас:\n"
        "https://t.me/dinamic_vpn_bot"
    )


async def handle_message(
    client: httpx.AsyncClient,
    pool: asyncpg.Pool,
    inflight: set[int],
    message: dict,
) -> None:
    from_id = int(message.get("from_id") or 0)
    peer_id = int(message.get("peer_id") or 0)
    if from_id <= 0 or peer_id <= 0:
        return

    if not is_temp_request(message):
        await send_message(client, peer_id, WELCOME_MESSAGE)
        return

    if from_id in inflight:
        return
    inflight.add(from_id)
    try:
        reply = await issue_temp_subscription(pool, from_id)
    except RemnaApiError:
        logger.exception("Failed to create temp subscription for vk_id=%s", from_id)
        reply = "Не удалось создать доступ. Попробуйте позже."
    except Exception:
        logger.exception("Unexpected error for vk_id=%s", from_id)
        reply = "Не удалось создать доступ. Попробуйте позже."
    finally:
        inflight.discard(from_id)

    await send_message(client, peer_id, reply)


async def get_long_poll_server(client: httpx.AsyncClient, group_id: int) -> dict:
    return await vk_call(client, "groups.getLongPollServer", group_id=group_id)


async def long_poll_loop(
    client: httpx.AsyncClient,
    pool: asyncpg.Pool,
    group_id: int,
) -> None:
    inflight: set[int] = set()
    server_info = await get_long_poll_server(client, group_id)
    logger.info("VK Long Poll started for group_id=%s", group_id)

    while True:
        try:
            response = await client.get(
                server_info["server"],
                params={
                    "act": "a_check",
                    "key": server_info["key"],
                    "ts": server_info["ts"],
                    "wait": 25,
                },
                timeout=35.0,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception:
            logger.exception("Long Poll request failed, reconnecting")
            await asyncio.sleep(3)
            server_info = await get_long_poll_server(client, group_id)
            continue

        failed = payload.get("failed")
        if failed == 1:
            server_info["ts"] = payload.get("ts", server_info["ts"])
            continue
        if failed in (2, 3):
            server_info = await get_long_poll_server(client, group_id)
            continue
        if failed:
            logger.warning("Unexpected Long Poll failed=%s, reconnecting", failed)
            server_info = await get_long_poll_server(client, group_id)
            continue

        server_info["ts"] = payload.get("ts", server_info["ts"])
        for update in payload.get("updates") or []:
            if update.get("type") != "message_new":
                continue
            obj = update.get("object") or {}
            message = obj.get("message") or obj
            try:
                await handle_message(client, pool, inflight, message)
            except Exception:
                logger.exception("Failed to handle VK message")


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    pool = await asyncpg.create_pool(
        host=DB_host,
        port=DB_port,
        user=DB_user,
        password=DB_password,
        database=DB_database,
        min_size=1,
        max_size=5,
    )

    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            group_id = _group_id_from_get_by_id(await vk_call(client, "groups.getById"))
            await long_poll_loop(client, pool, group_id)
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
