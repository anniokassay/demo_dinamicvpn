"""Выбор тарифа, пополнение баланса и создание платежа."""
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import api_client
from api_client import ApiError
from constants import TOPUP_OPTIONS
from decorators import require_user
from formatters import _format_user_tariff_info, _format_expire_ts
from keyboards import _payment_wait_keyboard
from pricing import _monthly_price, _payment_price, _subscription_topup_amount
from rendering import _render_message
from states import FlowStates, PaymentType

logger = logging.getLogger(__name__)

router = Router()


@router.callback_query(F.data.in_({"sub:new", "sub:topup", "menu:tariffs"}))
@require_user
async def tariff_entry_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    if callback.data == "sub:new" or not data.get("subscribe_id"):
        await _show_tariff_list(callback.message, state)
        return
    back_callback = "menu:subscribe" if callback.data == "sub:topup" else "menu:main"
    await _show_balance_topup(callback.message, state, back_callback=back_callback)


async def _show_balance_topup(
    message: Message,
    state: FSMContext,
    *,
    back_callback: str = "menu:main",
) -> None:
    data = await state.get_data()
    user_id = data.get("user_id")
    if not user_id:
        await _render_message(message, "Нажмите /start для начала работы.")
        return
    await state.set_state(FlowStates.select_tariff)
    try:
        tariff_data = await api_client.get_user_tariff(user_id)
    except ApiError as exc:
        await _render_message(message, f"Не удалось загрузить данные подписки: {exc.detail}")
        return
    sub_price = float(tariff_data["sub_price"])
    await state.update_data(
        sub_price=sub_price,
        tariff_id=tariff_data.get("tariff_id"),
        subscribe_id=tariff_data.get("subscribe_id"),
        payment_type=PaymentType.BALANCE,
    )
    text = f"<b>Пополнение баланса</b>\n\n{_format_user_tariff_info(tariff_data)}"
    builder = InlineKeyboardBuilder()
    for days, price_multiplier, days_text in TOPUP_OPTIONS:
        payment_price = _payment_price(sub_price, price_multiplier)
        amount_text = "Бесплатно" if payment_price == 0 else f"{payment_price} ₽"
        builder.button(
            text=f"{days_text} — {amount_text}",
            callback_data=f"btopup:{days}",
        )
    builder.button(text="Назад", callback_data=back_callback)
    builder.adjust(1)
    await _render_message(
        message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


async def _show_tariff_list(
    message: Message,
    state: FSMContext,
    *,
    back_callback: str = "menu:main",
    select_prefix: str = "tariff",
    title: str = "📋 <b>Доступные тарифы</b>",
    min_basic_price: float | None = None,
    exclude_tariff_id: int | None = None,
):
    await state.set_state(FlowStates.select_tariff)
    try:
        tariffs = await api_client.get_tariff_info()
    except ApiError as exc:
        await _render_message(message, f"Не удалось загрузить тарифы: {exc.detail}")
        return
    if min_basic_price is not None or exclude_tariff_id is not None:
        tariffs = [
            t
            for t in tariffs
            if (min_basic_price is None or float(t["basic_price"]) > min_basic_price)
            and (exclude_tariff_id is None or t["tariff_id"] != exclude_tariff_id)
        ]
    if not tariffs:
        await _render_message(
            message,
            "Нет доступных тарифов для перехода.",
            reply_markup=InlineKeyboardBuilder()
            .button(text="Назад", callback_data=back_callback)
            .as_markup(),
        )
        return
    text = f"{title}\n\n"
    builder = InlineKeyboardBuilder()
    for tariff in tariffs:
        basic_price = float(tariff["basic_price"])
        price_text = (
            "Бесплатно (1 день)" if basic_price == 0 else f"{_monthly_price(basic_price)} ₽/мес"
        )
        text += (
            f"🔹 <b>{tariff['tariff_name']}</b>\n"
            f"• Устройств: {tariff['max_devices']}\n"
            f"• Цена: {price_text}\n"
        )
        device_add_price = float(tariff.get("device_add_price", 0))
        if device_add_price > 0:
            text += (
                f"• Доп. устройства: до {tariff['max_added_devices']} "
                f"по {_monthly_price(device_add_price)} ₽\n"
            )
        if tariff.get("is_high_priority"):
            text += "• ⚡ Выделенный сервер\n"
        text += "\n"
        builder.button(
            text=tariff["tariff_name"],
            callback_data=f"{select_prefix}:{tariff['tariff_id']}",
        )
    builder.button(text="Назад", callback_data=back_callback)
    builder.adjust(1)
    await _render_message(
        message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data.startswith("tariff:"))
async def tariff_selected_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    tariff_id = int(callback.data.split(":")[1])
    try:
        tariffs = await api_client.get_tariff_info()
    except ApiError as exc:
        await _render_message(callback.message, f"Ошибка: {exc.detail}")
        return
    tariff = next((t for t in tariffs if t["tariff_id"] == tariff_id), None)
    if not tariff:
        await _render_message(callback.message, "Тариф не найден.")
        return
    basic_price = float(tariff["basic_price"])
    await state.update_data(
        tariff_id=tariff_id,
        tariff_name=tariff["tariff_name"],
        basic_price=basic_price,
        payment_type=PaymentType.TARIFF,
    )
    text = (
        f"Вы выбрали тариф: <b>{tariff['tariff_name']}</b>\n"
        f"Выберите сумму пополнения:"
    )
    builder = InlineKeyboardBuilder()
    for days, price_multiplier, days_text in TOPUP_OPTIONS:
        payment_price = _payment_price(basic_price, price_multiplier)
        amount_text = "Бесплатно" if payment_price == 0 else f"{payment_price} ₽"
        builder.button(
            text=f"{days_text} — {amount_text}",
            callback_data=f"topup:{days}",
        )
    builder.button(text="Назад", callback_data="menu:tariffs")
    builder.adjust(1)
    await _render_message(
        callback.message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


async def _create_topup_payment(
    message: Message,
    state: FSMContext,
    *,
    price: float,
    days: int,
    payment_type: PaymentType,
) -> None:
    """Общая логика для пополнения по тарифу (topup:) и по балансу (btopup:)."""
    option = next((item for item in TOPUP_OPTIONS if item[0] == days), None)
    if not option:
        await _render_message(message, "Некорректный период пополнения.")
        return
    _, price_multiplier, _ = option
    payment_amount = _payment_price(price, price_multiplier)
    topup_amount = _subscription_topup_amount(price, days)
    data = await state.get_data()
    try:
        payment = await api_client.create_payment(
            user_id=data["user_id"],
            payment_amount=payment_amount,
            telegram_username=data.get("telegram_username", ""),
            purpose=int(payment_type),
            tariff_id=int(data.get("tariff_id") or 0),
        )
    except ApiError as exc:
        await _render_message(message, f"Не удалось создать платёж: {exc.detail}")
        return
    await state.set_state(FlowStates.wait_payment)
    await state.update_data(
        payment_id=payment["payment_id"],
        payment_url=payment["payment_url"],
        topup_amount=topup_amount,
        topup_days=days,
        payment_type=payment_type,
    )
    await _render_message(
        message,
        f"Ваша ссылка на оплату:\n{payment['payment_url']}\n\n"
        "После оплаты бот пришлёт подтверждение автоматически.",
        reply_markup=_payment_wait_keyboard("menu:main").as_markup(),
        disable_web_page_preview=True,
        parse_mode="",
    )


@router.callback_query(F.data.startswith("topup:"))
@require_user
async def topup_selected_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    days = int(callback.data.split(":")[1])
    basic_price = float(data["basic_price"])
    await _create_topup_payment(
        callback.message,
        state,
        price=basic_price,
        days=days,
        payment_type=PaymentType.TARIFF,
    )


@router.callback_query(F.data.startswith("btopup:"))
@require_user
async def balance_topup_selected_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    days = int(callback.data.split(":")[1])
    sub_price = float(data.get("sub_price", 0))
    if sub_price <= 0:
        await _render_message(callback.message, "Не удалось определить стоимость подписки.")
        return
    await _create_topup_payment(
        callback.message,
        state,
        price=sub_price,
        days=days,
        payment_type=PaymentType.BALANCE,
    )


@router.callback_query(F.data == "sub:change_tariff")
@require_user
async def change_tariff_entry_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    if not data.get("subscribe_id"):
        await _render_message(
            callback.message,
            "Смена тарифа доступна только при активной подписке.",
            reply_markup=InlineKeyboardBuilder()
            .button(text="Назад", callback_data="menu:subscribe")
            .as_markup(),
        )
        return
    user_id = data.get("user_id")
    current_tariff_id = data.get("tariff_id")
    min_basic_price = None
    try:
        tariffs = await api_client.get_tariff_info()
        if current_tariff_id is None:
            user_tariff = await api_client.get_user_tariff(user_id)
            current_tariff_id = user_tariff.get("tariff_id")
            await state.update_data(tariff_id=current_tariff_id)
        current = next((t for t in tariffs if t["tariff_id"] == current_tariff_id), None)
        if current:
            min_basic_price = float(current["basic_price"])
    except ApiError as exc:
        await _render_message(callback.message, f"Не удалось загрузить тарифы: {exc.detail}")
        return
    await _show_tariff_list(
        callback.message,
        state,
        back_callback="menu:subscribe",
        select_prefix="changetariff",
        title="📋 <b>Выберите новый тариф</b>",
        min_basic_price=min_basic_price,
        exclude_tariff_id=current_tariff_id,
    )


@router.callback_query(F.data.startswith("changetariff:"))
@require_user
async def change_tariff_selected_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    tariff_id = int(callback.data.split(":")[1])
    data = await state.get_data()
    user_id = data.get("user_id")
    try:
        tariffs = await api_client.get_tariff_info()
    except ApiError as exc:
        await _render_message(callback.message, f"Ошибка: {exc.detail}")
        return
    tariff = next((t for t in tariffs if t["tariff_id"] == tariff_id), None)
    if not tariff:
        await _render_message(callback.message, "Тариф не найден.")
        return
    current_tariff_id = data.get("tariff_id")
    current_tariff = None
    if current_tariff_id is None:
        try:
            user_tariff = await api_client.get_user_tariff(user_id)
            current_tariff_id = user_tariff.get("tariff_id")
        except ApiError:
            pass
    if current_tariff_id is not None:
        current_tariff = next((t for t in tariffs if t["tariff_id"] == current_tariff_id), None)
    if current_tariff_id == tariff_id:
        await _render_message(
            callback.message,
            "Это ваш текущий тариф. Выберите другой.",
            reply_markup=InlineKeyboardBuilder()
            .button(text="Назад", callback_data="sub:change_tariff")
            .as_markup(),
        )
        return
    if current_tariff and float(tariff["basic_price"]) < float(current_tariff["basic_price"]):
        await _render_message(
            callback.message,
            "Нельзя перейти на более дешёвый тариф.",
            reply_markup=InlineKeyboardBuilder()
            .button(text="Назад", callback_data="sub:change_tariff")
            .as_markup(),
        )
        return
    try:
        result = await api_client.change_tariff(user_id, tariff_id)
    except ApiError as exc:
        await _render_message(
            callback.message,
            exc.detail,
            reply_markup=InlineKeyboardBuilder()
            .button(text="Назад", callback_data="menu:subscribe")
            .as_markup(),
        )
        return
    await state.update_data(tariff_id=tariff_id, subscribe_id=result.get("subscribe_id"))
    await state.set_state(None)
    text = (
        f"✅ Тариф изменён на <b>{tariff['tariff_name']}</b>.\n"
        f"Лимит устройств: {result.get('device_limit', '—')}\n"
    )
    if result.get("expire_ts"):
        text += f"Подписка действует до: {_format_expire_ts(result['expire_ts'])}\n"
    text += "\nСрок пересчитан по текущему балансу."
    await _render_message(
        callback.message,
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardBuilder()
        .button(text="К подписке", callback_data="menu:subscribe")
        .as_markup(),
    )
