"""Расчёт стоимости подписки и пополнений."""
from constants import DAYS_PER_MONTH


def _monthly_price(daily_price: float) -> int:
    return round(daily_price * DAYS_PER_MONTH)


def _payment_price(daily_price: float, price_multiplier: float) -> int:
    return round(_monthly_price(daily_price) * price_multiplier)


def _subscription_topup_amount(daily_price: float, days: int) -> float:
    return days * daily_price
