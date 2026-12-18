from typing import Any

import aiohttp

from config import API_BASE_URL

PAYMENT_PENDING_MESSAGE = "Ожидаем завершение платежа"

_REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
_session: aiohttp.ClientSession | None = None


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


def _get_session() -> aiohttp.ClientSession:
    """Возвращает переиспользуемую сессию (создаётся лениво в работающем loop)."""
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(timeout=_REQUEST_TIMEOUT)
    return _session


async def close_session() -> None:
    """Закрывает HTTP-сессию при остановке бота."""
    global _session
    if _session is not None and not _session.closed:
        await _session.close()
    _session = None


async def _request(
    method: str,
    path: str,
    *,
    params: dict | None = None,
    json: dict | None = None,
) -> Any:
    url = f"{API_BASE_URL}{path}"
    try:
        async with _get_session().request(
            method,
            url,
            params=params,
            json=json,
        ) as response:
            if response.status >= 400:
                try:
                    payload = await response.json()
                    detail = payload.get("detail", str(payload))
                except Exception:
                    detail = await response.text()
                raise ApiError(response.status, str(detail))
            return await response.json()
    except aiohttp.ClientError as exc:
        raise ApiError(
            0,
            f"API недоступен ({API_BASE_URL}). Запущен ли FastAPI? Ошибка: {exc}",
        ) from exc


async def check_user(
    telegram_id: int,
    telegram_username: str,
    referal_userid: int,
) -> dict:
    return await _request(
        "GET",
        "/subscribe/check_user",
        params={
            "telegram_id": telegram_id,
            "telegram_username": telegram_username,
            "referal_userid": referal_userid,
        },
    )


async def get_subscribe_data(subscribe_id: int) -> dict:
    return await _request(
        "GET",
        "/subscribe/get_subscribe_data",
        params={"subscribe_id": subscribe_id},
    )


async def get_tariff_info() -> list[dict]:
    return await _request("GET", "/subscribe/get_tariff_info")


async def get_referal_rating(user_id: int) -> list[dict]:
    return await _request(
        "GET",
        "/subscribe/get_referal_rating",
        params={"user_id": user_id},
    )


async def get_user_tariff(user_id: int) -> dict:
    return await _request(
        "GET",
        "/subscribe/get_user_tariff",
        params={"user_id": user_id},
    )


async def change_tariff(user_id: int, tariff_id: int) -> dict:
    return await _request(
        "POST",
        "/subscribe/change_tariff",
        json={"user_id": user_id, "tariff_id": tariff_id},
    )


async def issue_trial(user_id: int, days: int = 3) -> dict:
    return await _request(
        "POST",
        "/subscribe/issue_trial",
        json={"user_id": user_id, "days": days},
    )


async def get_device_add_info(user_id: int) -> dict:
    return await _request(
        "GET",
        "/subscribe/get_device_add_info",
        params={"user_id": user_id},
    )


async def get_user_device_info(user_id: int) -> dict:
    return await _request(
        "GET",
        "/subscribe/get_user_device_info",
        params={"user_id": user_id},
    )


async def delete_device(user_id: int, hwid: str) -> dict:
    return await _request(
        "POST",
        "/subscribe/delete_device",
        json={"user_id": user_id, "hwid": hwid},
    )


async def create_payment(
    user_id: int,
    payment_amount: float,
    telegram_username: str,
    *,
    purpose: int = 1,
    tariff_id: int = 0,
) -> dict:
    return await _request(
        "GET",
        "/subscribe/create_payment",
        params={
            "user_id": user_id,
            "payment_amount": payment_amount,
            "telegram_username": telegram_username,
            "purpose": purpose,
            "tariff_id": tariff_id,
        },
    )


async def get_yookassa_payment_info(
    user_id: int,
    payment_uuid: str,
    payment_type: int,
    *,
    topup_amount: float = 0,
    tariff_id: int = 0,
) -> str | dict:
    result = await _request(
        "GET",
        "/subscribe/get_yookassa_payment_info",
        params={
            "user_id": user_id,
            "payment_uuid": payment_uuid,
            "payment_type": payment_type,
            "topup_amount": topup_amount,
            "tariff_id": tariff_id,
        },
    )
    return result
