from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, TypedDict
from urllib import error, request

from dwh_config import (
    remna_api_key,
    remna_panel_url,
    remna_squad_uuids,
    remna_temp_squad_uuid,
)


class RemnaUserCreated(TypedDict):
    subscribe_url: str
    user_id: int


class RemnaApiError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.details = details


def _normalize_expire_at(expire_ts: str) -> str:
    if expire_ts.endswith(("Z", "z")) or "+" in expire_ts[-6:]:
        return expire_ts
    if "T" in expire_ts:
        return f"{expire_ts}Z"
    return expire_ts

def _resolve_internal_squad_uuid(internal_squad_name: str) -> str:
    squad_key = internal_squad_name.strip().lower()
    if squad_key in remna_squad_uuids:
        return remna_squad_uuids[squad_key]
    if len(internal_squad_name) == 36 and internal_squad_name.count("-") == 4:
        return internal_squad_name
    raise RemnaApiError(
        f"Unknown internal squad: {internal_squad_name}",
        details={"known_squads": list(remna_squad_uuids.keys())},
    )


def _build_create_user_payload(
    telegram_username: str,
    telegram_id: int,
    device_limit: int,
    expire_ts: str,
    internal_squad_name: str,
) -> dict[str, Any]:
    return {
        "username": telegram_username,
        "status": "ACTIVE",
        "trafficLimitBytes": 0,
        "trafficLimitStrategy": "NO_RESET",
        "expireAt": _normalize_expire_at(expire_ts),
        "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "telegramId": telegram_id,
        "hwidDeviceLimit": device_limit,
        "activeInternalSquads": [_resolve_internal_squad_uuid(internal_squad_name)],
    }


def _parse_create_user_response(body: dict[str, Any]) -> RemnaUserCreated:
    user = body.get("response")
    if not isinstance(user, dict):
        raise RemnaApiError("Remnawave API returned an unexpected response format", details=body)

    subscribe_url = user.get("subscriptionUrl")
    user_id = user.get("id")
    if not subscribe_url or user_id is None:
        raise RemnaApiError(
            "Remnawave API response is missing subscriptionUrl or id",
            details=body,
        )

    return {
        "subscribe_url": subscribe_url,
        "user_id": user_id,
    }


def create_user(
    telegram_username: str,
    telegram_id: int,
    device_limit: int,
    expire_ts: str,
    internal_squad_name: str,
) -> RemnaUserCreated:
    url = f"{remna_panel_url.rstrip('/')}/api/users"
    payload = _build_create_user_payload(
        telegram_username=telegram_username,
        telegram_id=telegram_id,
        device_limit=device_limit,
        expire_ts=expire_ts,
        internal_squad_name=internal_squad_name,
    )
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {remna_api_key}",
        },
        method="POST",
    )

    try:
        with request.urlopen(req, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        details: Any
        try:
            details = json.loads(exc.read().decode("utf-8"))
            message = details.get("message", str(exc))
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            details = None
            message = str(exc)
        raise RemnaApiError(message, status_code=exc.code, details=details) from exc
    except error.URLError as exc:
        raise RemnaApiError(f"Failed to reach Remnawave panel: {exc.reason}") from exc
    except Exception as exc:
        raise RemnaApiError(f"Failed to reach Remnawave panel: {exc}") from exc
    return _parse_create_user_response(body)


async def acreate_user(
    telegram_username: str,
    telegram_id: int,
    device_limit: int,
    expire_ts: str,
    internal_squad_name: str,
) -> RemnaUserCreated:
    return await asyncio.to_thread(
        create_user,
        telegram_username,
        telegram_id,
        device_limit,
        expire_ts,
        internal_squad_name,
    )


TEMP_SQUAD_UUID = remna_temp_squad_uuid


def _build_create_temp_user_payload(
    username: str,
    device_limit: int,
    expire_ts: str,
    squad_uuid: str,
) -> dict[str, Any]:
    return {
        "username": username,
        "status": "ACTIVE",
        "trafficLimitBytes": 0,
        "trafficLimitStrategy": "NO_RESET",
        "expireAt": _normalize_expire_at(expire_ts),
        "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "hwidDeviceLimit": device_limit,
        "activeInternalSquads": [_resolve_internal_squad_uuid(squad_uuid)],
    }


def create_temp_user(
    username: str,
    device_limit: int,
    expire_ts: str,
    squad_uuid: str = TEMP_SQUAD_UUID,
) -> RemnaUserCreated:
    url = f"{remna_panel_url.rstrip('/')}/api/users"
    payload = _build_create_temp_user_payload(username, device_limit, expire_ts, squad_uuid)
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {remna_api_key}",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        details: Any
        try:
            details = json.loads(exc.read().decode("utf-8"))
            message = details.get("message", str(exc))
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            details = None
            message = str(exc)
        raise RemnaApiError(message, status_code=exc.code, details=details) from exc
    except error.URLError as exc:
        raise RemnaApiError(f"Failed to reach Remnawave panel: {exc.reason}") from exc
    except Exception as exc:
        raise RemnaApiError(f"Failed to reach Remnawave panel: {exc}") from exc
    return _parse_create_user_response(body)


async def acreate_temp_user(
    username: str,
    device_limit: int,
    expire_ts: str,
    squad_uuid: str = TEMP_SQUAD_UUID,
) -> RemnaUserCreated:
    return await asyncio.to_thread(
        create_temp_user,
        username,
        device_limit,
        expire_ts,
        squad_uuid,
    )


def _remna_request(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    url = f"{remna_panel_url.rstrip('/')}{path}"
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {remna_api_key}",
        },
        method=method,
    )
    try:
        with request.urlopen(req, timeout=30) as response:
            raw = response.read().decode("utf-8").strip()
            return json.loads(raw) if raw else None
    except error.HTTPError as exc:
        details: Any
        try:
            details = json.loads(exc.read().decode("utf-8"))
            message = details.get("message", str(exc)) if isinstance(details, dict) else str(exc)
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            details = None
            message = str(exc)
        raise RemnaApiError(message, status_code=exc.code, details=details) from exc
    except error.URLError as exc:
        raise RemnaApiError(f"Failed to reach Remnawave panel: {exc.reason}") from exc


def _assign_internal_squad(remna_user_id: int, internal_squad_name: str) -> None:
    """Заменяет internal squad пользователя.

    PATCH /api/users с activeInternalSquads на этой панели уходит в
    GET /api/users/by-id/{id}, которого нет. Группу ставим отдельным
    bulk-запросом: снять старые сквады и назначить нужный.
    """
    squad_uuid = _resolve_internal_squad_uuid(internal_squad_name)
    _remna_request(
        "POST",
        "/api/users/bulk/update-squads",
        {
            "userIds": [int(remna_user_id)],
            "activeInternalSquads": [squad_uuid],
        },
    )


def update_user(
    remna_user_id: int,
    *,
    expire_ts: str | None = None,
    device_limit: int | None = None,
    internal_squad_name: str | None = None,
) -> None:
    if expire_ts is None and device_limit is None and internal_squad_name is None:
        raise RemnaApiError("Nothing to update for Remnawave user")

    if expire_ts is not None or device_limit is not None:
        payload: dict[str, Any] = {"id": int(remna_user_id)}
        if expire_ts is not None:
            payload["expireAt"] = _normalize_expire_at(expire_ts)
        if device_limit is not None:
            payload["hwidDeviceLimit"] = device_limit
        _remna_request("PATCH", "/api/users", payload)

    if internal_squad_name is not None:
        _assign_internal_squad(remna_user_id, internal_squad_name)


async def aupdate_user(
    remna_user_id: int,
    *,
    expire_ts: str | None = None,
    device_limit: int | None = None,
    internal_squad_name: str | None = None,
) -> None:
    await asyncio.to_thread(
        update_user,
        remna_user_id,
        expire_ts=expire_ts,
        device_limit=device_limit,
        internal_squad_name=internal_squad_name,
    )


def delete_device(remna_user_id: int, hwid: str) -> None:
    url = f"{remna_panel_url.rstrip('/')}/api/hwid/devices/delete"
    payload = {"userId": remna_user_id, "hwid": hwid}
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {remna_api_key}",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as response:
            raw = response.read().decode("utf-8").strip()
            if raw:
                json.loads(raw)
    except error.HTTPError as exc:
        details: Any
        try:
            details = json.loads(exc.read().decode("utf-8"))
            message = details.get("message", str(exc))
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            details = None
            message = str(exc)
        raise RemnaApiError(message, status_code=exc.code, details=details) from exc
    except error.URLError as exc:
        raise RemnaApiError(f"Failed to reach Remnawave panel: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise RemnaApiError(
            "Remnawave API returned an invalid JSON response",
            details=str(exc),
        ) from exc


async def adelete_device(remna_user_id: int, hwid: str) -> None:
    await asyncio.to_thread(delete_device, remna_user_id, hwid)

