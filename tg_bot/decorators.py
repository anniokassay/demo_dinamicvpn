"""Декораторы для хендлеров aiogram."""
import functools

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from constants import NO_USER_TEXT
from rendering import _render_message


def require_user(handler):
    """Прерывает обработку, если в стейте нет user_id, прося нажать /start.

    Заменяет повторявшуюся во многих хендлерах проверку контекста.
    aiogram передаёт событие позиционно, а зависимости (state и т.д.) —
    по ключевым именам, поэтому wrapper сохраняет эту сигнатуру.
    """

    @functools.wraps(handler)
    async def wrapper(event, state: FSMContext, *args, **kwargs):
        data = await state.get_data()
        if not data.get("user_id"):
            if isinstance(event, CallbackQuery):
                await event.answer()
                target: Message = event.message
            else:
                target = event
            await _render_message(target, NO_USER_TEXT)
            return None
        return await handler(event, state, *args, **kwargs)

    return wrapper
