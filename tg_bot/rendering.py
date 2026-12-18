"""Отправка/редактирование сообщений и общие экраны."""
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

from keyboards import _main_menu_keyboard


async def _render_message(
    message: Message,
    text: str,
    *,
    reply_markup=None,
    parse_mode: str | None = None,
    disable_web_page_preview: bool | None = None,
    edit: bool = True,
) -> None:
    kwargs: dict = {"text": text}
    if reply_markup is not None:
        kwargs["reply_markup"] = reply_markup
    if parse_mode is not None:
        kwargs["parse_mode"] = parse_mode
    if disable_web_page_preview is not None:
        kwargs["disable_web_page_preview"] = disable_web_page_preview
    if edit:
        try:
            await message.edit_text(**kwargs)
        except TelegramBadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                await message.answer(**kwargs)
        return
    await message.answer(**kwargs)


async def _show_main_menu(
    message: Message,
    text: str = "⚡️Пользуйся крутым VPN по выгодной цене. Cкидка 50%⚡️",
    *,
    edit: bool = False,
) -> None:
    await _render_message(
        message,
        text,
        reply_markup=_main_menu_keyboard().as_markup(),
        parse_mode="",
        edit=edit,
    )
