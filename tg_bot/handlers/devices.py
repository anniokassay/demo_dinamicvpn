"""Управление устройствами и оплата расширения лимита."""
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import api_client
from api_client import ApiError
from constants import INSTRUCTION_TEXT, NO_USER_TEXT
from decorators import require_user
from formatters import _format_device_add_offer, _format_device_info
from keyboards import _back_button, _payment_wait_keyboard
from rendering import _render_message
from services import _get_user_context
from states import FlowStates, PaymentType

logger = logging.getLogger(__name__)

router = Router()


async def _start_device_add_payment(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    user_id = data.get("user_id")
    if not user_id:
        await _render_message(message, NO_USER_TEXT)
        return
    try:
        add_info = await api_client.get_device_add_info(user_id)
    except ApiError as exc:
        await _render_message(
            message,
            f"Не удалось загрузить данные: {exc.detail}",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    if not add_info.get("can_add_device"):
        await _render_message(
            message,
            "Достигнут максимальный лимит устройств для вашего тарифа.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    days_remaining = int(add_info.get("days_remaining", 0))
    if days_remaining <= 0:
        await _render_message(
            message,
            "Срок подписки истёк. Сначала продлите подписку.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    payment_amount = float(add_info["payment_amount"])
    if payment_amount <= 0:
        await _render_message(
            message,
            "Не удалось рассчитать сумму доплаты.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    try:
        payment = await api_client.create_payment(
            user_id=user_id,
            payment_amount=payment_amount,
            telegram_username=data.get("telegram_username", ""),
            purpose=int(PaymentType.DEVICE),
        )
    except ApiError as exc:
        await _render_message(
            message,
            f"Не удалось создать платёж: {exc.detail}",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    await state.set_state(FlowStates.wait_payment)
    await state.update_data(
        payment_id=payment["payment_id"],
        payment_url=payment["payment_url"],
        payment_type=PaymentType.DEVICE,
    )
    await _render_message(
        message,
        f"{_format_device_add_offer(add_info)}\n\n"
        f"Ваша ссылка на оплату:\n{payment['payment_url']}\n\n"
        "После оплаты бот пришлёт подтверждение автоматически.",
        parse_mode="HTML",
        reply_markup=_payment_wait_keyboard("sub:devices").as_markup(),
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "sub:devices")
@require_user
async def devices_menu_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id, sub_data = await _get_user_context(state)
    text = (
        f"<b>Управление устройствами</b>\n\n"
        f"{_format_device_info(sub_data)}"
    )
    builder = InlineKeyboardBuilder()
    #builder.button(text="Добавить устройство", callback_data="dev:add")
    if sub_data and sub_data.get("status") == "active":
        builder.button(text="Удалить устройство", callback_data="dev:remove")
    #if sub_data and sub_data.get("is_allow_add"):
    #    builder.button(text="Расширить лимит устройств", callback_data="dev:extend")
    builder.button(text="Назад", callback_data="menu:subscribe")
    builder.adjust(1)
    await _render_message(
        callback.message,
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data == "dev:add")
@require_user
async def add_device_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id, sub_data = await _get_user_context(state)
    if not sub_data:
        await _render_message(
            callback.message,
            "Сначала оформите подписку.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    if not sub_data.get("is_allow_add"):
        await _render_message(
            callback.message,
            "Ваш тариф не поддерживает добавление устройств.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    paired = sub_data.get("device_paired", 0)
    limit = sub_data.get("device_limit", 0)
    if limit and paired >= limit:
        try:
            add_info = await api_client.get_device_add_info(user_id)
        except ApiError as exc:
            logger.warning("get_device_add_info failed for %s: %s", user_id, exc.detail)
            add_info = None
        if add_info and add_info.get("can_add_device"):
            builder = InlineKeyboardBuilder()
            builder.button(text="Расширить лимит", callback_data="dev:extend")
            builder.button(text="Назад", callback_data="sub:devices")
            builder.adjust(1)
            await _render_message(
                callback.message,
                f"⚠️ Достигнут лимит устройств ({paired}/{limit}).\n\n"
                f"Вы можете расширить лимит до {add_info['max_device_limit']} устройств.",
                reply_markup=builder.as_markup(),
            )
            return
        builder = InlineKeyboardBuilder()
        builder.button(text="Инструкция по подключению", callback_data="menu:instruction")
        builder.button(text="Назад", callback_data="sub:devices")
        builder.adjust(1)
        await _render_message(
            callback.message,
            f"{INSTRUCTION_TEXT}\n\n"
            f"⚠️ Достигнут лимит устройств ({paired}/{limit}). "
            f"Удалите устройство, чтобы добавить новое.",
            parse_mode="HTML",
            reply_markup=builder.as_markup(),
        )
        return
    await _render_message(
        callback.message,
        "Добавление устройства — в разработке.",
        reply_markup=_back_button("sub:devices").as_markup(),
    )


def _device_button_label(device_name: str | None, user_agent: str | None) -> str:
    name = (device_name or "Устройство").strip()
    agent = (user_agent or "").strip()
    label = f"{name} || {agent}" if agent else name
    return label[:64]


@router.callback_query(F.data == "dev:remove")
@require_user
async def remove_device_menu_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id, sub_data = await _get_user_context(state)
    if not sub_data or sub_data.get("status") != "active":
        await _render_message(
            callback.message,
            "Сначала оформите подписку.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    try:
        device_info = await api_client.get_user_device_info(user_id)
    except ApiError as exc:
        await _render_message(
            callback.message,
            f"Не удалось загрузить устройства: {exc.detail}",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    devices = device_info.get("devices") or []
    if not devices:
        await _render_message(
            callback.message,
            "Нет привязанных устройств.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    paired = device_info.get("device_paired", len(devices))
    limit = device_info.get("device_limit", sub_data.get("device_limit", 0))
    await state.update_data(remove_devices=devices)
    builder = InlineKeyboardBuilder()
    for index, device in enumerate(devices):
        builder.button(
            text=_device_button_label(device.get("device_name"), device.get("user_agent")),
            callback_data=f"dev:del:{index}",
        )
    builder.button(text="Назад", callback_data="sub:devices")
    builder.adjust(1)
    await _render_message(
        callback.message,
        f"<b>Удаление устройства</b>\n\n"
        f"Привязано: {paired}/{limit}\n"
        f"Выберите устройство для удаления:",
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data.startswith("dev:del:"))
@require_user
async def remove_device_confirm_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    user_id, _ = await _get_user_context(state)
    try:
        index = int(callback.data.split(":")[-1])
    except ValueError:
        await _render_message(
            callback.message,
            "Некорректный выбор устройства.",
            reply_markup=_back_button("dev:remove").as_markup(),
        )
        return
    data = await state.get_data()
    devices = data.get("remove_devices") or []
    if index < 0 or index >= len(devices):
        await _render_message(
            callback.message,
            "Устройство не найдено. Обновите список.",
            reply_markup=_back_button("dev:remove").as_markup(),
        )
        return
    device = devices[index]
    hwid = device.get("device_hwid")
    if not hwid:
        await _render_message(
            callback.message,
            "Не удалось определить устройство.",
            reply_markup=_back_button("dev:remove").as_markup(),
        )
        return
    try:
        await api_client.delete_device(user_id, hwid)
    except ApiError as exc:
        await _render_message(
            callback.message,
            f"Не удалось удалить устройство: {exc.detail}",
            reply_markup=_back_button("dev:remove").as_markup(),
        )
        return
    label = _device_button_label(device.get("device_name"), device.get("user_agent"))
    await state.update_data(remove_devices=None)
    await _render_message(
        callback.message,
        f"Устройство «{label}» удалено.",
        reply_markup=_back_button("sub:devices").as_markup(),
    )


@router.callback_query(F.data == "dev:extend")
@require_user
async def extend_device_limit_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    try:
        add_info = await api_client.get_device_add_info(data["user_id"])
    except ApiError as exc:
        await _render_message(
            callback.message,
            f"Не удалось загрузить данные: {exc.detail}",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    if not add_info.get("can_add_device"):
        await _render_message(
            callback.message,
            "Достигнут максимальный лимит устройств для вашего тарифа.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    if int(add_info.get("days_remaining", 0)) <= 0:
        await _render_message(
            callback.message,
            "Срок подписки истёк. Сначала продлите подписку.",
            reply_markup=_back_button("sub:devices").as_markup(),
        )
        return
    builder = InlineKeyboardBuilder()
    builder.button(text="Оплатить", callback_data="dev:add_pay")
    builder.button(text="Назад", callback_data="sub:devices")
    builder.adjust(1)
    await _render_message(
        callback.message,
        _format_device_add_offer(add_info),
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data == "dev:add_pay")
async def device_add_pay_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _start_device_add_payment(callback.message, state)
