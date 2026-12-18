"""Проверка и обработка результата оплаты YooKassa."""
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import api_client
from api_client import PAYMENT_PENDING_MESSAGE, ApiError
from formatters import _format_expire_ts, _format_subscription_link
from keyboards import _add_copy_link_button, _payment_wait_keyboard
from rendering import _render_message
from services import _refresh_subscribe_id
from states import PaymentType

logger = logging.getLogger(__name__)

router = Router()


@router.callback_query(F.data == "pay:check")
async def check_payment_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Проверяю оплату...")
    await _process_payment(callback.message, state)


async def _process_payment(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = data.get("user_id")
    payment_id = data.get("payment_id")
    payment_type = data.get("payment_type", PaymentType.TARIFF)
    topup_amount = data.get("topup_amount", 0)
    tariff_id = data.get("tariff_id", 0)
    if not user_id or not payment_id:
        await _render_message(
            message,
            "Данные платежа не найдены. Выберите тариф заново.",
        )
        return
    if payment_type == PaymentType.TARIFF and (not tariff_id or topup_amount is None):
        await _render_message(
            message,
            "Данные платежа не найдены. Выберите тариф заново.",
        )
        return
    try:
        result = await api_client.get_yookassa_payment_info(
            user_id=user_id,
            payment_uuid=payment_id,
            payment_type=int(payment_type),
            topup_amount=topup_amount or 0,
            tariff_id=tariff_id or 0,
        )
    except ApiError as exc:
        await _render_message(message, f"Ошибка проверки: {exc.detail}")
        return
    if result == PAYMENT_PENDING_MESSAGE:
        payment_url = data.get("payment_url", "")
        url_block = f"\n{payment_url}\n\n" if payment_url else "\n"
        await _render_message(
            message,
            f"Оплата ещё не получена.{url_block}"
            "Завершите платёж — бот пришлёт подтверждение автоматически.",
            reply_markup=_payment_wait_keyboard("menu:main").as_markup(),
            disable_web_page_preview=True,
            parse_mode="",
        )
        return
    await state.set_state(None)
    await _refresh_subscribe_id(
        state,
        data.get("telegram_id", message.chat.id),
        data.get("telegram_username", ""),
    )
    if payment_type == PaymentType.BALANCE and isinstance(result, dict):
        expire_text = _format_expire_ts(result.get("expire_ts"))
        builder = InlineKeyboardBuilder()
        builder.button(text="В начало", callback_data="menu:main")
        builder.adjust(1)
        await _render_message(
            message,
            f"✅ Оплата успешна!\n"
            f"Баланс пополнен, подписка продлена до {expire_text}.",
            parse_mode="HTML",
            reply_markup=builder.as_markup(),
        )
        return
    if payment_type == PaymentType.DEVICE and isinstance(result, dict):
        builder = InlineKeyboardBuilder()
        builder.button(text="В начало", callback_data="menu:main")
        builder.adjust(1)
        await _render_message(
            message,
            f"✅ Оплата успешна!\n"
            f"Лимит устройств увеличен до {result.get('device_limit', '—')}.",
            parse_mode="HTML",
            reply_markup=builder.as_markup(),
        )
        return
    subscribe_url = result.strip() if isinstance(result, str) else ""
    config_block = f"\n\n{_format_subscription_link(subscribe_url)}" if subscribe_url else ""
    builder = InlineKeyboardBuilder()
    _add_copy_link_button(builder, subscribe_url)
    builder.button(text="Инструкция по установке", callback_data="menu:instruction")
    builder.button(text="В начало", callback_data="menu:main")
    builder.adjust(1)
    await _render_message(
        message,
        f"✅ Оплата успешна!\nНаслаждайтесь подпиской{config_block}",
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )
