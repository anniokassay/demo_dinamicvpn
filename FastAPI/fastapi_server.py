import logging
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal

import asyncpg
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel
from yookassa import Configuration, Payment
from yookassa.domain.common import SecurityHelper
from yookassa.domain.notification import WebhookNotificationEventType, WebhookNotificationFactory

from dwh_config import DB_database, DB_host, DB_password, DB_port, DB_user, yookassa_account_id, yookassa_key
from payment_processing import (
    PAYMENT_PENDING_MESSAGE,
    load_payment_context,
    process_succeeded_payment,
)
from telegram_notify import notify_payment_success
from remna_api import RemnaApiError, acreate_user, aupdate_user

logger = logging.getLogger(__name__)

pool = None

Configuration.account_id = yookassa_account_id
Configuration.secret_key = yookassa_key

@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool

    pool = await asyncpg.create_pool(
        host=DB_host,
        port=DB_port,
        user=DB_user,
        password=DB_password,
        database=DB_database,
        min_size=2,
        max_size=10,
    )

    yield

    await pool.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


_LOCAL_PROXY_IPS = frozenset({"127.0.0.1", "::1"})


def _client_ip(request: Request) -> str:
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return ""


def _is_trusted_yookassa_source(request: Request) -> bool:
    client_ip = _client_ip(request)
    if not client_ip:
        return True
    if client_ip in _LOCAL_PROXY_IPS:
        # Запрос пришёл через локальный nginx — проверка IP YooKassa на уровне прокси.
        return True
    return SecurityHelper().is_ip_trusted(client_ip)


def _metadata_int(metadata: dict | None, key: str, default: int = 0) -> int:
    if not metadata:
        return default
    raw = metadata.get(key)
    if raw is None:
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


# Поиск и создание пользователя (telegram_id) -> [user_id, is_new_user, user_type, subscribe_id]
@app.get("/subscribe/check_user")
async def check_user(
    telegram_id: int,
    telegram_username: str,
    referal_userid: int = 0,
):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT user_id, is_new_user, user_type, subscribe_id
            FROM vpn.check_user($1, $2, $3)
            """,
            telegram_id,
            telegram_username,
            referal_userid,
        )
        if not row:
            raise HTTPException(status_code=404, detail="Cannot get user_id")
        
        result = {
            "user_id": row["user_id"],
            "is_new_user": row["is_new_user"],
            "user_type": row["user_type"],
            "subscribe_id": row["subscribe_id"],
        }
        
    return result

# Получение данных подписки (subscribe_id) -> subscribe_json
@app.get("/subscribe/get_subscribe_data")
async def get_subscribe_data(
    subscribe_id: int,
):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT subscribe_id, status, user_id, subscribe_url, device_limit, device_paired, is_allow_add, expire_ts
            FROM vpn.get_subscribe_data($1)
            WHERE status IN ('active', 'expired')
            """,
            subscribe_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail="Cannot get subscribe info")

        result = {
            "subscribe_id": row["subscribe_id"],
            "status": row["status"],
            "user_id": row["user_id"],
            "subscribe_url": row["subscribe_url"],
            "device_limit": row["device_limit"],
            "device_paired": row["device_paired"],
            "is_allow_add": row["is_allow_add"],
            "expire_ts": row["expire_ts"],
        }

    return result

# Получение данных тарифов [tariff_id,tariff_name,..]
@app.get("/subscribe/get_tariff_info")
async def get_tariff_info(
):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT tariff_id, tariff_name, max_devices, basic_price, max_added_devices, device_add_price, is_high_priority, is_allow_add
            FROM vpn.get_tariff_info()
            WHERE is_public
            """
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Cannot get tariff_info")

        result = [
            {
                "tariff_id": row["tariff_id"],
                "tariff_name": row["tariff_name"],
                "max_devices": row["max_devices"],
                "basic_price": row["basic_price"],
                "max_added_devices": row["max_added_devices"],
                "device_add_price": row["device_add_price"],
                "is_high_priority": row["is_high_priority"],
                "is_allow_add": row["is_allow_add"],
            }
            for row in rows
        ]

    return result

# Расчёт доплаты за расширение лимита устройств
@app.get("/subscribe/get_device_add_info")
async def get_device_add_info(
    user_id: int,
):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT can_add_device, device_limit, max_device_limit,
                   days_remaining, device_add_price, payment_amount
              FROM vpn.get_device_add_info($1)
            """,
            user_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail="Cannot get device add info")

        result = {
            "can_add_device": row["can_add_device"],
            "device_limit": row["device_limit"],
            "max_device_limit": row["max_device_limit"],
            "days_remaining": row["days_remaining"],
            "device_add_price": row["device_add_price"],
            "payment_amount": row["payment_amount"],
        }

    return result

# Создание платежа yookassa
# purpose: 1 — новая подписка, 2 — пополнение баланса, 3 — увеличение лимита устройств
@app.get("/subscribe/create_payment")
async def create_payment(
    user_id: int,
    payment_amount: Decimal,
    telegram_username: str,
    purpose: int = 1,
    tariff_id: int = 0,
):
    payment = Payment.create({
        "amount": {
            "value": f"{payment_amount:.2f}",
            "currency": "RUB"
        },
        "confirmation": {
            "type": "redirect",
            "return_url": "https://t.me/Dinamic_vpn_bot"
        },
        "capture": True,
        "description": f"Оплата подписки для {telegram_username}",
        "metadata": {
            "user_id": str(user_id),
            "purpose": str(purpose),
            "tariff_id": str(tariff_id or 0),
        },
    }, uuid.uuid4())
    
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CALL vpn.create_payment($1, $2, $3, $4, $5, $6, $7)
            """,
            user_id,
            payment.id,
            "yookassa",
            payment_amount,
            payment.status,
            purpose,
            tariff_id or None,
        )
    return {
        "payment_id": payment.id,
        "payment_url": payment.confirmation.confirmation_url,
        "user_id": user_id,
    }

# Данные тарифа и баланса активного пользователя
@app.get("/subscribe/get_user_tariff")
async def get_user_tariff(
    user_id: int,
):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT balance, expire_ts, days_remaining, t_name, sub_price, subscribe_id, tariff_id
            FROM vpn.get_user_tariff($1)
            """,
            user_id,
        )
        if not row:
            raise HTTPException(status_code=404, detail="Cannot get user tariff")

        result = {
            "balance": row["balance"],
            "expire_ts": row["expire_ts"],
            "days_remaining": row["days_remaining"],
            "t_name": row["t_name"],
            "sub_price": row["sub_price"],
            "subscribe_id": row["subscribe_id"],
            "tariff_id": row["tariff_id"],
        }

    return result

# Проверка успешности платежа (ручной fallback)
@app.get("/subscribe/get_yookassa_payment_info")
async def get_yookassa_payment_info(
    user_id: int,
    payment_uuid: str,
    payment_type: int,
    topup_amount: Decimal = Decimal(0),
    tariff_id: int = 0,
):
    payment = Payment.find_one(payment_uuid)
    if payment.status != "succeeded":
        return PAYMENT_PENDING_MESSAGE

    metadata = getattr(payment, "metadata", None) or {}
    resolved_type = payment_type or _metadata_int(metadata, "purpose", 1)
    resolved_tariff = tariff_id or _metadata_int(metadata, "tariff_id")

    result = await process_succeeded_payment(
        pool,
        payment_uuid,
        payment_type=resolved_type,
        tariff_id=resolved_tariff,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    if result.already_processed and not result.payload:
        context = await load_payment_context(pool, payment_uuid)
        if context and context.status == "succeeded":
            if payment_type == 1:
                async with pool.acquire() as conn:
                    row = await conn.fetchrow(
                        """
                        SELECT subscribe_url
                          FROM vpn.subscribe
                         WHERE user_id = $1
                           AND status IN ('active', 'expired')
                         ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, id DESC
                         LIMIT 1
                        """,
                        user_id,
                    )
                return row["subscribe_url"] if row and row["subscribe_url"] else ""
            return {"payment_type": payment_type, "already_processed": True}
    return result.payload


@app.post("/webhook/yookassa")
async def yookassa_webhook(request: Request):
    client_ip = _client_ip(request)
    if not _is_trusted_yookassa_source(request):
        logger.warning("YooKassa webhook отклонён: недоверенный IP %s", client_ip)
        return Response(status_code=400)

    try:
        body = await request.json()
        notification = WebhookNotificationFactory().create(body)
    except Exception as exc:
        logger.exception("Некорректное webhook-уведомление YooKassa: %s", exc)
        return Response(status_code=400)

    if notification.event != WebhookNotificationEventType.PAYMENT_SUCCEEDED:
        return Response(status_code=200)

    payment_obj = notification.object
    payment_uuid = payment_obj.id
    if payment_obj.status != "succeeded":
        return Response(status_code=200)

    context = await load_payment_context(pool, payment_uuid)
    if context is None:
        logger.warning("Webhook: платёж %s не найден в БД", payment_uuid)
        return Response(status_code=200)
    metadata = getattr(payment_obj, "metadata", None) or {}
    tariff_id = context.tariff_id or int(metadata.get("tariff_id") or 0) or None
    purpose = context.purpose or int(metadata.get("purpose") or 1)

    logger.info(
        "Webhook payment.succeeded: uuid=%s user_id=%s purpose=%s tariff_id=%s status=%s",
        payment_uuid,
        context.user_id,
        purpose,
        tariff_id,
        context.status,
    )

    try:
        result = await process_succeeded_payment(
            pool,
            payment_uuid,
            payment_type=purpose,
            tariff_id=tariff_id,
        )
    except HTTPException as exc:
        logger.error(
            "Ошибка обработки платежа %s (HTTP %s): %s",
            payment_uuid,
            exc.status_code,
            exc.detail,
        )
        return Response(status_code=200)
    except Exception:
        logger.exception("Неожиданная ошибка обработки платежа %s", payment_uuid)
        return Response(status_code=200)

    if result and not result.already_processed:
        notified = await notify_payment_success(context.telegram_id, result)
        logger.info(
            "Webhook: платёж %s обработан, telegram_id=%s notified=%s",
            payment_uuid,
            context.telegram_id,
            notified,
        )
    elif result and result.already_processed:
        logger.info("Webhook: платёж %s уже был обработан ранее", payment_uuid)

    return Response(status_code=200)


class ChangeTariffRequest(BaseModel):
    user_id: int
    tariff_id: int


@app.post("/subscribe/change_tariff")
async def change_user_tariff(req: ChangeTariffRequest):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT subscribe_id, subscribe_url, remna_user_id, device_limit,
                   expire_ts, internal_squad_name, sub_price
              FROM vpn.change_tariff($1, $2)
            """,
            req.user_id,
            req.tariff_id,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Cannot change tariff")

    remna_user_id = row["remna_user_id"]
    expire_ts = row["expire_ts"]
    if remna_user_id and expire_ts is not None:
        try:
            await aupdate_user(
                remna_user_id,
                expire_ts=expire_ts.isoformat(),
                device_limit=row["device_limit"],
                internal_squad_name=row["internal_squad_name"],
            )
        except RemnaApiError as exc:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Тариф и лимит устройств обновлены, "
                    f"но группу в панели назначить не удалось: {exc}"
                ),
            ) from exc

    return {
        "subscribe_id": row["subscribe_id"],
        "subscribe_url": row["subscribe_url"],
        "device_limit": row["device_limit"],
        "expire_ts": expire_ts.isoformat() if expire_ts else None,
        "sub_price": float(row["sub_price"]),
        "tariff_id": req.tariff_id,
    }


# Список устройств пользователя (user_id) -> device_paired, device_limit, devices[]
@app.get("/subscribe/get_user_device_info")
async def get_user_device_info(
    user_id: int,
):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT device_paired, device_limit, device_name, user_agent, device_hwid
              FROM vpn.get_user_device_info($1)
            """,
            user_id,
        )

    devices = [
        {
            "device_name": row["device_name"],
            "user_agent": row["user_agent"],
            "device_hwid": row["device_hwid"],
        }
        for row in rows
    ]
    device_paired = rows[0]["device_paired"] if rows else 0
    device_limit = rows[0]["device_limit"] if rows else 0

    return {
        "device_paired": device_paired,
        "device_limit": device_limit,
        "devices": devices,
    }


# Удаление устройства по hwid (remnawave + vpn.device)
class DeleteDeviceRequest(BaseModel):
    user_id: int
    hwid: str


@app.post("/subscribe/delete_device")
async def delete_user_device(req: DeleteDeviceRequest):
    async with pool.acquire() as conn:
        deleted = await conn.fetchval(
            """
            SELECT vpn.remnawave_delete_device($1, $2)
            """,
            req.user_id,
            req.hwid,
        )

    if not deleted:
        raise HTTPException(status_code=502, detail="Cannot delete device")

    return {"deleted": True}


class IssueTrialRequest(BaseModel):
    user_id: int
    days: int = 3


@app.post("/subscribe/issue_trial")
async def issue_trial_subscribe(req: IssueTrialRequest):
    """Одноразовая тестовая подписка Basic для нового пользователя."""
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                SELECT telegram_username, telegram_id, device_limit, expire_ts,
                       internal_squad_name, subscribe_id
                  FROM vpn.create_trial_subscribe($1, $2)
                """,
                req.user_id,
                req.days,
            )
        except asyncpg.PostgresError as exc:
            detail = str(exc).split("\n", 1)[0]
            status = 409 if "already" in detail.lower() or "not eligible" in detail.lower() else 400
            raise HTTPException(status_code=status, detail=detail) from exc

    if not row:
        raise HTTPException(status_code=404, detail="Cannot create trial subscribe")

    telegram_username = row["telegram_username"]
    telegram_id = row["telegram_id"]
    device_limit = row["device_limit"]
    expire_ts = row["expire_ts"]
    internal_squad_name = row["internal_squad_name"]
    subscribe_id = row["subscribe_id"]

    try:
        remna_user = await acreate_user(
            telegram_username=telegram_username,
            telegram_id=telegram_id,
            device_limit=device_limit,
            expire_ts=expire_ts.isoformat(),
            internal_squad_name=internal_squad_name,
        )
    except RemnaApiError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                f"Тестовая подписка создана в БД, но не удалось оформить в панели. "
                f"Обратитесь в поддержку. {exc}"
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

    return {
        "subscribe_id": subscribe_id,
        "subscribe_url": subscribe_url,
        "expire_ts": expire_ts.isoformat() if expire_ts else None,
        "device_limit": device_limit,
    }


# Рейтинг рефералов (user_id) -> place, tg_user_name, referal_count, referal_url
@app.get("/subscribe/get_referal_rating")
async def get_referal_rating(
    user_id: int,
):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT place, tg_user_name, referal_count, referal_url
            FROM vpn.get_referal_info($1)
            """,
            user_id,
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Cannot get referal rating")

        result = [
            {
                "place": row["place"],
                "tg_user_name": row["tg_user_name"],
                "referal_count": row["referal_count"],
                "referal_url": row["referal_url"],
            }
            for row in rows
        ]

    return result
