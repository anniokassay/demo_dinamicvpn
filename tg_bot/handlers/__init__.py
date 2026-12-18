"""Сборка всех роутеров бота в один корневой роутер."""
from aiogram import Router

from handlers.menu import router as menu_router
from handlers.subscribe import router as subscribe_router
from handlers.devices import router as devices_router
from handlers.tariffs import router as tariffs_router
from handlers.payments import router as payments_router


def get_root_router() -> Router:
    root = Router()
    root.include_router(menu_router)
    root.include_router(subscribe_router)
    root.include_router(devices_router)
    root.include_router(tariffs_router)
    root.include_router(payments_router)
    return root
