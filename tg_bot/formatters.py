"""Форматирование пользовательских сообщений и парсинг дат."""
from datetime import datetime, timezone

from constants import COPY_LINK_BUTTON, COPY_TEXT_LIMIT, DISPLAY_TZ


def _escape_html(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _format_copyable_link(url: str, title: str) -> str:
    """Отдельный блок ссылки: его видно в тексте, а кнопка копирует его целиком."""
    text = url.strip()
    lines = [
        f"<b>{title}</b>",
        f"<pre>{_escape_html(text)}</pre>",
    ]
    if 0 < len(text) <= COPY_TEXT_LIMIT:
        lines.append(f"Нажмите «{COPY_LINK_BUTTON}» — она скопируется целиком.")
    return "\n".join(lines)


def _format_subscription_link(url: str) -> str:
    return _format_copyable_link(url, "Ссылка на подписку")


def _referal_url(rows: list[dict]) -> str:
    if not rows:
        return ""
    return (rows[0].get("referal_url") or "").strip()


def _parse_expire_ts(expire_ts: str | None) -> datetime | None:
    if not expire_ts:
        return None
    normalized = expire_ts.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _days_remaining(expire_ts: str | None) -> int | None:
    expires_at = _parse_expire_ts(expire_ts)
    if not expires_at:
        return None
    delta = expires_at - datetime.now(timezone.utc)
    return max(0, delta.days)


def _format_expire_ts(expire_ts) -> str:
    if expire_ts is None:
        return "—"
    if isinstance(expire_ts, str):
        parsed = _parse_expire_ts(expire_ts)
    else:
        parsed = expire_ts
    if not parsed:
        return expire_ts if isinstance(expire_ts, str) else "—"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(DISPLAY_TZ).strftime("%d.%m.%Y %H:%M")


def _format_tariff_summary(tariff_data: dict) -> str:
    sub_price = float(tariff_data["sub_price"])
    balance = float(tariff_data["balance"])
    return (
        f"Ваша подписка: <b>{tariff_data['t_name']}</b>\n"
        f"Истекает: {_format_expire_ts(tariff_data.get('expire_ts'))}\n"
        f"Осталось дней: {tariff_data.get('days_remaining', '—')}\n"
        f"Стоимость подписки: {sub_price:g} ₽/день\n"
        f"Ваш баланс: {balance:g} ₽"
    )


def _format_subscribe_info(
    tariff_data: dict | None,
    sub_data: dict | None,
) -> str:
    if not tariff_data and not sub_data:
        return "У вас пока нет подписок."
    lines: list[str] = []
    is_expired = bool(sub_data and sub_data.get("status") == "expired")
    if is_expired:
        lines.append("⚠️ Подписка истекла. Пополните баланс, чтобы восстановить доступ.")
        lines.append("")
    if tariff_data:
        lines.append(_format_tariff_summary(tariff_data))
    elif sub_data:
        days_left = _days_remaining(sub_data.get("expire_ts"))
        days_text = str(days_left) if days_left is not None else "—"
        lines.extend([
            f"Истекает: {_format_expire_ts(sub_data.get('expire_ts'))}",
            f"Осталось дней: {days_text}",
        ])
    if sub_data:
        if not is_expired:
            lines.append("")
            lines.append(
                f"Устройства: {sub_data.get('device_paired', 0)}"
                f"/{sub_data.get('device_limit', 0)}"
            )
        sub_url = sub_data.get("subscribe_url")
        if sub_url:
            lines.extend(["", _format_subscription_link(sub_url)])
    return "\n".join(lines)


def _format_referal_rating(rows: list[dict]) -> str:
    if not rows:
        return "Нет данных о реферальной программе."
    user_row = rows[0]
    top_rows = rows[1:]
    place = user_row.get("place", "—")
    referal_url = _referal_url(rows)
    if referal_url:
        referal_block = _format_copyable_link(referal_url, "Ваша реферальная ссылка")
    else:
        referal_block = (
            "<b>Ваша реферальная ссылка</b>\n"
            "Будет доступна после приобретения подписки"
        )
    lines = [
        "<b>Реферальная программа🔥</b>",
        "",
        "За каждого пользователя, перешедшего по вашей ссылке вы получаете <b>+ день подписки</b>",
        "Каждый платеж такого пользователя приносит вам <b>10%</b> на баланс",
        "",
        referal_block,
        "",
        "<b>Ими гордится сервис:</b>",
    ]
    if top_rows:
        header = f"{'Место':<6}{'Никнейм':<16}{'Кол-во приглашений':>18}"
        table_lines = [header, "-" * 40]
        for row in top_rows:
            row_place = str(row.get("place", "—"))
            name = (row.get("tg_user_name") or "—")[:14]
            count = str(row.get("referal_count", "—"))
            table_lines.append(f"{row_place:<6}{name:<16}{count:>18}")
        lines.append(f"<pre>{chr(10).join(table_lines)}</pre>")
        lines.append(f"Ваша позиция в рейтинге: <b>{place}</b>")
    else:
        lines.append("Пока нет участников в рейтинге.")
        lines.append(f"Ваша позиция в рейтинге: <b>{place}</b>")
    return "\n".join(lines)


def _format_user_tariff_info(tariff_data: dict) -> str:
    return f"{_format_tariff_summary(tariff_data)}\n\nВыберите сумму пополнения:"


def _format_device_info(sub_data: dict | None) -> str:
    if not sub_data:
        return "Нет данных об устройствах."
    paired = sub_data.get("device_paired", 0)
    limit = sub_data.get("device_limit", 0)
    return (
        f"Привязано устройств: {paired}/{limit}\n\n"
        "Выберите действие:"
    )


def _format_device_add_offer(add_info: dict) -> str:
    payment_amount = float(add_info["payment_amount"])
    device_add_price = float(add_info["device_add_price"])
    days = add_info.get("days_remaining", 0)
    return (
        "<b>Расширение лимита устройств</b>\n\n"
        f"Текущий лимит: {add_info['device_limit']}/{add_info['max_device_limit']}\n"
        f"Стоимость доп. устройства: {device_add_price:g} ₽/день\n"
        f"Осталось дней подписки: {days}\n"
        f"Сумма к доплате: <b>{payment_amount:g} ₽</b>"
    )
