"""Фабрики inline-клавиатур."""
from aiogram.types import CopyTextButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from constants import COPY_LINK_BUTTON, COPY_TEXT_LIMIT


def _main_menu_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="Купить подписку", callback_data="menu:tariffs")
    builder.button(text="Подписка", callback_data="menu:subscribe")
    builder.button(text="Инструкции", callback_data="menu:instructions")
    builder.button(text="Поддержка", callback_data="menu:support")
    builder.button(text="Реферальная программа", callback_data="sub:referral")
    builder.adjust(1, 2, 2)
    return builder


def _instructions_menu_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="Инструкция по подключению", callback_data="menu:instruction")
    builder.button(
        text="Инструкция по доступу ozon/wb/gosuslugi..",
        callback_data="menu:instruction:access",
    )
    builder.button(text="Назад", callback_data="menu:main")
    builder.adjust(1)
    return builder


def _add_copy_link_button(builder: InlineKeyboardBuilder, url: str | None) -> bool:
    """Кнопка копирует ссылку в буфер на любом клиенте, включая iPhone."""
    text = (url or "").strip()
    if not text or len(text) > COPY_TEXT_LIMIT:
        return False
    builder.button(
        text=COPY_LINK_BUTTON,
        copy_text=CopyTextButton(text=text),
        style="primary",
    )
    return True


def _back_button(callback_data: str) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="Назад", callback_data=callback_data)
    return builder

def _payment_keyboard(cancel_callback: str) -> InlineKeyboardBuilder:
    """Клавиатура ожидания оплаты с проверкой статуса."""
    builder = InlineKeyboardBuilder()
    builder.button(text="Проверить оплату", callback_data="pay:check")
    builder.button(text="Отменить", callback_data=cancel_callback)
    builder.adjust(1)
    return builder

def _payment_wait_keyboard(cancel_callback: str) -> InlineKeyboardBuilder:
    """Клавиатура ожидания оплаты (уведомление придёт автоматически)."""
    builder = InlineKeyboardBuilder()
    builder.button(text="Отменить", callback_data=cancel_callback)
    builder.adjust(1)
    return builder
