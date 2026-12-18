"""Раздел «Подписка»: обзор, действующие подписки, реферальная программа."""
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

import api_client
from api_client import ApiError
from decorators import require_user
from formatters import _format_referal_rating, _format_subscribe_info
from keyboards import _add_copy_link_button, _back_button
from rendering import _render_message
from services import _get_user_context

logger = logging.getLogger(__name__)

router = Router()


@router.callback_query(F.data == "menu:subscribe")
@require_user
async def subscribe_menu_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(None)
    user_id, sub_data = await _get_user_context(state)
    tariff_data = None
    data = await state.get_data()
    if data.get("subscribe_id"):
        try:
            tariff_data = await api_client.get_user_tariff(user_id)
            await state.update_data(tariff_id=tariff_data.get("tariff_id"))
        except ApiError as exc:
            logger.warning("get_user_tariff failed for %s: %s", user_id, exc.detail)
    text = f"<b>Подписка</b>\n\n{_format_subscribe_info(tariff_data, sub_data)}"
    builder = InlineKeyboardBuilder()
    sub_url = sub_data.get("subscribe_url") if sub_data else None
    _add_copy_link_button(builder, sub_url)
    is_active = bool(sub_data and sub_data.get("status") == "active")
    if is_active:
        builder.button(text="Сменить тариф", callback_data="sub:change_tariff")
    builder.button(text="Пополнить баланс", callback_data="sub:topup")
    #builder.button(text="Действующие подписки", callback_data="sub:active") #Пока пользователь может иметь только 1 подписку
    if is_active:
        builder.button(text="Управление устройствами", callback_data="sub:devices")
    builder.button(text="Назад", callback_data="menu:main")
    builder.adjust(1)
    await _render_message(
        callback.message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data == "sub:active")
@require_user
async def active_subscribes_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id, sub_data = await _get_user_context(state)
    tariff_data = None
    if sub_data:
        try:
            tariff_data = await api_client.get_user_tariff(user_id)
        except ApiError as exc:
            logger.warning("get_user_tariff failed for %s: %s", user_id, exc.detail)
    text = f"<b>Действующие подписки</b>\n\n{_format_subscribe_info(tariff_data, sub_data)}"
    builder = InlineKeyboardBuilder()
    sub_url = sub_data.get("subscribe_url") if sub_data else None
    _add_copy_link_button(builder, sub_url)
    builder.button(text="Оформить новую подписку", callback_data="sub:new")
    builder.button(text="Назад", callback_data="menu:subscribe")
    builder.adjust(1)
    await _render_message(
        callback.message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data == "sub:referral")
@require_user
async def referral_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    user_id = data.get("user_id")
    try:
        rating_rows = await api_client.get_referal_rating(user_id)
    except ApiError as exc:
        await _render_message(
            callback.message,
            f"Не удалось загрузить рейтинг: {exc.detail}",
            reply_markup=_back_button("menu:main").as_markup(),
        )
        return
    text = _format_referal_rating(rating_rows)
    referal_url = ""
    if rating_rows:
        referal_url = (rating_rows[0].get("referal_url") or "").strip()
    builder = InlineKeyboardBuilder()
    _add_copy_link_button(builder, referal_url)
    builder.button(text="Назад", callback_data="menu:main")
    builder.adjust(1)
    await _render_message(
        callback.message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )
