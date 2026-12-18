"""Обработка успешных платежей YooKassa (общая логика для webhook и ручной проверки)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import asyncpg
from fastapi import HTTPException

from remna_api import RemnaApiError, acreate_user, aupdate_user

PAYMENT_PENDING_MESSAGE = "Ожидаем завершение платежа"


@dataclass
class PaymentContext:
    user_id: int
    purpose: int
    tariff_id: int
    telegram_id: int
    status: str


@dataclass
class PaymentResult:
    purpose: int
    already_processed: bool
    payload: str | dict[str, Any]


async def load_payment_context(
    pool: asyncpg.Pool,
    payment_uuid: str,
) -> PaymentContext | None:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT user_id, purpose, tariff_id, status, telegram_id
              FROM vpn.get_payment_by_uuid($1)
            """,
            payment_uuid,
        )
    if not row:
        return None
    return PaymentContext(
        user_id=row["user_id"],
        purpose=int(row["purpose"]),
        tariff_id=int(row["tariff_id"] or 0),
        telegram_id=row["telegram_id"],
        status=row["status"],
    )


async def fulfill_payment(
    pool: asyncpg.Pool,
    *,
    user_id: int,
    payment_uuid: str,
    payment_type: int,
    tariff_id: int = 0,
) -> PaymentResult:
    if payment_type == 1:
        payload = await _fulfill_tariff(pool, user_id, payment_uuid, tariff_id)
        return PaymentResult(purpose=1, already_processed=False, payload=payload)
    if payment_type == 2:
        payload = await _fulfill_balance(pool, user_id, payment_uuid)
        return PaymentResult(purpose=2, already_processed=False, payload=payload)
    if payment_type == 3:
        payload = await _fulfill_device(pool, user_id, payment_uuid)
        return PaymentResult(purpose=3, already_processed=False, payload=payload)
    raise HTTPException(status_code=400, detail="Unknown payment_type")


async def process_succeeded_payment(
    pool: asyncpg.Pool,
    payment_uuid: str,
    *,
    payment_type: int | None = None,
    tariff_id: int | None = None,
) -> PaymentResult | None:
    """Обрабатывает успешный платёж. None — платёж не найден в БД."""
    context = await load_payment_context(pool, payment_uuid)
    if context is None:
        return None

    resolved_type = payment_type if payment_type is not None else context.purpose
    resolved_tariff = tariff_id if tariff_id is not None else context.tariff_id

    if context.status == "succeeded":
        return PaymentResult(
            purpose=resolved_type,
            already_processed=True,
            payload={},
        )

    return await fulfill_payment(
        pool,
        user_id=context.user_id,
        payment_uuid=payment_uuid,
        payment_type=resolved_type,
        tariff_id=resolved_tariff,
    )


async def _fulfill_tariff(
    pool: asyncpg.Pool,
    user_id: int,
    payment_uuid: str,
    tariff_id: int,
) -> str:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT telegram_username, telegram_id, device_limit, expire_ts,
                   internal_squad_name, subscribe_id, remna_user_id, subscribe_url
              FROM vpn.create_subscribe($1, $2, $3)
            """,
            user_id,
            tariff_id,
            payment_uuid,
        )
    telegram_username = row["telegram_username"]
    telegram_id = row["telegram_id"]
    device_limit = row["device_limit"]
    expire_ts = row["expire_ts"].isoformat()
    internal_squad_name = row["internal_squad_name"]
    subscribe_id = row["subscribe_id"]
    remna_user_id = row["remna_user_id"]
    subscribe_url = row["subscribe_url"]

    # Восстановление / повтор: обновляем существующего пользователя Remnawave.
    if remna_user_id:
        try:
            await aupdate_user(
                remna_user_id,
                expire_ts=expire_ts,
                device_limit=device_limit,
                internal_squad_name=internal_squad_name,
            )
        except RemnaApiError as exc:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"обратитесь в поддержку, оплата прошла, ошибка продления подписки. "
                    f"uuid оплаты: {payment_uuid}. {exc}"
                ),
            ) from exc
        return subscribe_url or ""

    try:
        remna_user = await acreate_user(
            telegram_username=telegram_username,
            telegram_id=telegram_id,
            device_limit=device_limit,
            expire_ts=expire_ts,
            internal_squad_name=internal_squad_name,
        )
    except RemnaApiError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                f"обратитесь в поддержку, оплата прошла, ошибка оформления подписки. "
                f"uuid оплаты: {payment_uuid}. {exc}"
            ),
        ) from exc
    subscribe_url = remna_user["subscribe_url"]
    remna_user_id = remna_user["user_id"]
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CALL vpn.update_subscribe($1, $2, $3)
            """,
            subscribe_id,
            subscribe_url,
            remna_user_id,
        )
    return subscribe_url


async def _fulfill_balance(
    pool: asyncpg.Pool,
    user_id: int,
    payment_uuid: str,
) -> dict[str, Any]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT subscribe_id, subscribe_url, remna_user_id, device_limit, expire_ts
              FROM vpn.topup_balance($1, $2)
            """,
            user_id,
            payment_uuid,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Cannot topup balance")
    remna_user_id = row["remna_user_id"]
    expire_ts = row["expire_ts"].isoformat()
    subscribe_url = row["subscribe_url"] or ""
    if remna_user_id:
        try:
            await aupdate_user(remna_user_id, expire_ts=expire_ts)
        except RemnaApiError as exc:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"обратитесь в поддержку, оплата прошла, ошибка продления подписки. "
                    f"uuid оплаты: {payment_uuid}. {exc}"
                ),
            ) from exc
    return {
        "payment_type": 2,
        "expire_ts": expire_ts,
        "subscribe_url": subscribe_url,
    }


async def _fulfill_device(
    pool: asyncpg.Pool,
    user_id: int,
    payment_uuid: str,
) -> dict[str, Any]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT subscribe_id, subscribe_url, remna_user_id, device_limit, expire_ts
              FROM vpn.add_device_limit($1, $2)
            """,
            user_id,
            payment_uuid,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Cannot add device limit")
    remna_user_id = row["remna_user_id"]
    device_limit = row["device_limit"]
    subscribe_url = row["subscribe_url"] or ""
    if remna_user_id:
        try:
            await aupdate_user(remna_user_id, device_limit=device_limit)
        except RemnaApiError as exc:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"обратитесь в поддержку, оплата прошла, ошибка увеличения лимита. "
                    f"uuid оплаты: {payment_uuid}. {exc}"
                ),
            ) from exc
    return {
        "payment_type": 3,
        "device_limit": device_limit,
        "subscribe_url": subscribe_url,
    }
