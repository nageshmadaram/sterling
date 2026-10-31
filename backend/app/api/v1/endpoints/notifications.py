"""Notification centre and notification channels.

* ``GET  /notifications``                    - the user's notifications + unread counts
* ``POST /notifications/ack``                - acknowledge some or all
* ``GET  /notifications/channels``           - every channel, availability, last delivery
* ``POST /notifications/channels``           - add an Apprise URL (administrator)
* ``PUT  /notifications/channels/{id}``      - enable/disable, severity, categories
* ``DELETE /notifications/channels/{id}``    - remove an Apprise channel (administrator)
* ``POST /notifications/channels/{id}/test`` - send a test through one channel

Saved URLs are encrypted at rest and only ever returned masked.
"""
from __future__ import annotations

import asyncio
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.auth import DEFAULT_USER_ID, UserContext, get_current_user
from app.core.configuration_access import require_configuration
from app.services import db
from app.services.notifications import notification_router as nr
from app.services.notifications.notification_router import notification_router

router = APIRouter(prefix="/notifications", tags=["notifications"])

Severity = Literal["INFO", "WARNING", "CRITICAL"]
Category = Literal["control", "risk", "broker", "order", "trade", "storage", "system", "test"]


def _uid(user: UserContext) -> str:
    return user.user_id


def _is_administrator(user: UserContext) -> bool:
    if user.view or user.owner_uid:
        return False
    try:
        from app.services.auth import configuration_policy

        return bool(configuration_policy.read(user.user_id).get("administrator"))
    except Exception:  # noqa: BLE001
        return False


def visible_uids(user: UserContext) -> list[str]:
    """The user's own alerts, plus platform alerts (``default``) for the administrator."""
    uids = [_uid(user)]
    if _uid(user) != DEFAULT_USER_ID and _is_administrator(user):
        uids.append(DEFAULT_USER_ID)
    return uids


def _require_db() -> None:
    if not db.is_available():
        raise HTTPException(503, "Notification database unavailable")


def _require_live(user: UserContext) -> None:
    if user.view or user.owner_uid:
        raise HTTPException(403, "Notification channels are set from the LIVE view.")


@router.get("")
async def list_notifications(
    limit: int = 50, unacknowledged: bool = False, user: UserContext = Depends(get_current_user),
) -> dict:
    _require_db()
    uids = visible_uids(user)
    items = await asyncio.to_thread(
        notification_router.list_for, uids, limit=limit, unacknowledged_only=unacknowledged,
    )
    counts = await asyncio.to_thread(notification_router.counts, uids)
    return {"items": items, **counts}


class AckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: Optional[List[str]] = Field(default=None, max_length=200)
    all: bool = False


@router.post("/ack")
async def acknowledge(body: AckIn, user: UserContext = Depends(get_current_user)) -> dict:
    _require_db()
    if not body.all and not body.ids:
        raise HTTPException(422, "Choose notifications to acknowledge.")
    changed = await asyncio.to_thread(
        notification_router.acknowledge, visible_uids(user), None if body.all else body.ids,
        user.username or user.user_id,
    )
    counts = await asyncio.to_thread(notification_router.counts, visible_uids(user))
    return {"acknowledged": changed, **counts}


def _apprise_installed() -> bool:
    from app.services.notifications.channels import _import_apprise

    return _import_apprise() is not None


@router.get("/channels")
async def list_channels(user: UserContext = Depends(get_current_user)) -> dict:
    _require_db()
    channels = await asyncio.to_thread(notification_router.channel_status, _uid(user))
    return {
        "channels": channels,
        "administrator": _is_administrator(user),
        "apprise_installed": await asyncio.to_thread(_apprise_installed),
        "escalate_after_s": nr.escalate_after_s(),
        "critical_ready": any(c["critical_capable"] and c["last_success_ms"] for c in channels),
    }


class ChannelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=4, max_length=2048)
    label: str = Field(default="", max_length=80)
    min_severity: Severity = "INFO"
    categories: List[Category] = Field(default_factory=list, max_length=8)
    enabled: bool = True


class ChannelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    min_severity: Severity = "INFO"
    categories: List[Category] = Field(default_factory=list, max_length=8)
    label: str = Field(default="", max_length=80)
    url: str = Field(default="", max_length=2048)


def _channel_out(uid: str, channel_id: str) -> dict:
    for item in notification_router.channel_status(uid):
        if item["id"] == channel_id:
            return item
    raise HTTPException(404, "Channel not found")


@router.post("/channels")
async def create_channel(body: ChannelIn, user: UserContext = Depends(get_current_user)) -> dict:
    _require_db()
    _require_live(user)
    # The server fetches whatever URL is saved here: administrator only.
    require_configuration(user, "telegram", "create", administrator_only=True)
    try:
        cid = await asyncio.to_thread(
            nr.save_channel, _uid(user), kind="apprise", url=body.url, label=body.label,
            min_severity=body.min_severity, categories=body.categories, enabled=body.enabled,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return await asyncio.to_thread(_channel_out, _uid(user), cid)


@router.put("/channels/{channel_id}")
async def update_channel(channel_id: str, body: ChannelUpdate, user: UserContext = Depends(get_current_user)) -> dict:
    _require_db()
    _require_live(user)
    if channel_id.startswith("env:"):
        raise HTTPException(409, "This channel comes from STERLING_NOTIFY_URLS; change it there.")
    if channel_id in nr.BUILTIN_CHANNELS:
        kind = channel_id
    else:
        require_configuration(user, "telegram", "update", channel_id, administrator_only=True)
        kind = "apprise"
    try:
        await asyncio.to_thread(
            nr.save_channel, _uid(user), kind=kind, channel_id=None if kind != "apprise" else channel_id,
            url=body.url, label=body.label, min_severity=body.min_severity,
            categories=body.categories, enabled=body.enabled,
        )
    except KeyError:
        raise HTTPException(404, "Channel not found") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return await asyncio.to_thread(_channel_out, _uid(user), channel_id)


@router.delete("/channels/{channel_id}")
async def delete_channel(channel_id: str, user: UserContext = Depends(get_current_user)) -> dict:
    _require_db()
    _require_live(user)
    require_configuration(user, "telegram", "update", channel_id, administrator_only=True)
    try:
        removed = await asyncio.to_thread(nr.delete_channel, _uid(user), channel_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    if not removed:
        raise HTTPException(404, "Channel not found")
    return {"removed": True}


@router.post("/channels/{channel_id}/test")
async def test_channel(channel_id: str, user: UserContext = Depends(get_current_user)) -> dict:
    _require_db()
    _require_live(user)
    try:
        result = await notification_router.send_test(_uid(user), channel_id)
    except KeyError:
        raise HTTPException(404, "Channel not found") from None
    return {"delivered": result.ok, "detail": "Delivered" if result.ok else (result.error or "Not delivered")}
