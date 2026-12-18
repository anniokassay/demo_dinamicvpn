#"Telegram-бот по схеме Miro: https://miro.com/app/board/uXjVHEMNpkM=/"
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonCommands

import api_client
from config import bot_API_TOKEN
from handlers import get_root_router

if not bot_API_TOKEN:
    raise SystemExit(
        "Задайте BOT_API_TOKEN в окружении. Образец: scripts/server/env.example"
    )

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

bot = Bot(token=bot_API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
dp.include_router(get_root_router())


async def _setup_bot_menu() -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
    ])
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())


async def _on_shutdown() -> None:
    await api_client.close_session()


async def main():
    dp.shutdown.register(_on_shutdown)
    await _setup_bot_menu()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
