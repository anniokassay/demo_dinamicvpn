"""FSM-состояния и перечисления бота."""
from enum import IntEnum

from aiogram.fsm.state import State, StatesGroup


class FlowStates(StatesGroup):
    select_tariff = State()
    wait_payment = State()


class PaymentType(IntEnum):
    """Назначение платежа (ранее передавалось «сырыми» числами)."""

    TARIFF = 1
    BALANCE = 2
    DEVICE = 3
