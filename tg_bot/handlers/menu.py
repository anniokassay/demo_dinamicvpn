"""Главное меню: /start, возврат в меню, инструкция, поддержка."""
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

import api_client
from api_client import ApiError
from constants import (
    INSTRUCTION_ACCESS_TEXT,
    INSTRUCTION_TEXT,
    SUPPORT_URL,
    TRIAL_DAYS,
    VIDEO_GUIDE_URL,
)
from formatters import _format_subscription_link
from keyboards import _add_copy_link_button, _instructions_menu_keyboard
from rendering import _render_message, _show_main_menu

logger = logging.getLogger(__name__)

router = Router()


def _trial_welcome_text(subscribe_url: str) -> str:
    return (
        f"🎁 Вам выдана тестовая подписка <b>Basic</b> (1 устройство) на {TRIAL_DAYS} дня!\n\n"
        f"Если вам нужно больше устройств:\n"
        f"Меню -> Подписка -> Сменить тариф:\n\n"
        f"{_format_subscription_link(subscribe_url)}\n\n"
        f"{INSTRUCTION_TEXT}\n\n"
        f"🎬 Видео-инструкция: {VIDEO_GUIDE_URL}"
    )


@router.message(Command("start"))
async def start_handler(message: Message, state: FSMContext):
    await state.clear()
    telegram_id = message.from_user.id
    telegram_username = message.from_user.username or message.from_user.id
    ref_user_id = 0
    if message.text:
        parts = message.text.split(maxsplit=1)
        if len(parts) > 1 and parts[1].isdigit():
            ref_user_id = int(parts[1])
    try:
        user_data = await api_client.check_user(
            telegram_id=telegram_id,
            telegram_username=str(telegram_username),
            referal_userid=ref_user_id,
        )
    except ApiError as exc:
        await message.answer(f"Ошибка сервиса: {exc.detail}")
        return
    except Exception as exc:
        logger.exception("Unexpected error in start_handler for %s", telegram_id)
        await message.answer(f"Ошибка: {exc}")
        return

    subscribe_id = user_data.get("subscribe_id")
    if user_data.get("is_new_user") and not subscribe_id:
        try:
            trial = await api_client.issue_trial(
                user_id=user_data["user_id"],
                days=TRIAL_DAYS,
            )
            subscribe_id = trial.get("subscribe_id")
            subscribe_url = trial.get("subscribe_url")
            if subscribe_url:
                trial_keyboard = InlineKeyboardBuilder()
                has_copy_button = _add_copy_link_button(trial_keyboard, subscribe_url)
                await message.answer(
                    _trial_welcome_text(subscribe_url),
                    parse_mode="HTML",
                    disable_web_page_preview=False,
                    reply_markup=trial_keyboard.as_markup() if has_copy_button else None,
                )
        except ApiError as exc:
            if exc.status not in (400, 409):
                logger.exception(
                    "Failed to issue trial for user_id=%s: %s",
                    user_data["user_id"],
                    exc.detail,
                )
                await message.answer(
                    f"Не удалось выдать тестовую подписку: {exc.detail}"
                )

    await state.update_data(
        user_id=user_data["user_id"],
        subscribe_id=subscribe_id,
        telegram_username=str(telegram_username),
        telegram_id=telegram_id,
    )
    greeting = "⚡️Успей урвать крутой VPN по выгодной цене. Cкидка 50%⚡️"
    await _show_main_menu(message, greeting)


@router.callback_query(F.data == "menu:main")
async def main_menu_handler(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(None)
    await _show_main_menu(callback.message, edit=True)


@router.callback_query(F.data == "menu:instructions")
async def instructions_menu_handler(callback: CallbackQuery):
    await callback.answer()
    await _render_message(
        callback.message,
        "Выберите инструкцию:",
        reply_markup=_instructions_menu_keyboard().as_markup(),
    )


@router.callback_query(F.data == "menu:instruction")
async def instruction_handler(callback: CallbackQuery):
    await callback.answer()
    builder = InlineKeyboardBuilder()
    builder.button(text="Назад", callback_data="menu:instructions")
    await _render_message(
        callback.message,
        INSTRUCTION_TEXT,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data == "menu:instruction:access")
async def instruction_access_handler(callback: CallbackQuery):
    await callback.answer()
    builder = InlineKeyboardBuilder()
    builder.button(text="Назад", callback_data="menu:instructions")
    await _render_message(
        callback.message,
        INSTRUCTION_ACCESS_TEXT,
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data == "menu:support")
async def support_handler(callback: CallbackQuery):
    await callback.answer()
    builder = InlineKeyboardBuilder()
    builder.button(text="Написать в поддержку", url=SUPPORT_URL)
    builder.button(text="Назад", callback_data="menu:main")
    builder.adjust(1)
    await _render_message(
        callback.message,
        "Откройте чат с аккаунтом поддержки:",
        reply_markup=builder.as_markup(),
        parse_mode="",
    )
