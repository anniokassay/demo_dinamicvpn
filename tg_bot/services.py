"""Получение пользовательского/подписочного контекста через API."""
import logging

from aiogram.fsm.context import FSMContext

import api_client
from api_client import ApiError

logger = logging.getLogger(__name__)


async def _get_user_context(state: FSMContext) -> tuple[int | None, dict | None]:
    data = await state.get_data()
    user_id = data.get("user_id")
    subscribe_id = data.get("subscribe_id")
    if not user_id or not subscribe_id:
        return user_id, None
    try:
        sub_data = await api_client.get_subscribe_data(subscribe_id)
    except ApiError as exc:
        logger.warning("get_subscribe_data failed for %s: %s", subscribe_id, exc.detail)
        return user_id, None
    return user_id, sub_data


async def _refresh_subscribe_id(
    state: FSMContext,
    telegram_id: int,
    telegram_username: str,
) -> None:
    try:
        user_data = await api_client.check_user(
            telegram_id=telegram_id,
            telegram_username=telegram_username,
            referal_userid=0,
        )
    except ApiError as exc:
        logger.warning("check_user refresh failed for %s: %s", telegram_id, exc.detail)
        return
    await state.update_data(
        user_id=user_data["user_id"],
        subscribe_id=user_data.get("subscribe_id"),
    )
