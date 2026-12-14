"""Channel adapters for the notification router.

Each adapter is small and does one thing: tell whether it can deliver
(``availability``) and deliver one notification (``send``).  Every external
dependency is injectable so tests run with fakes and no network.

Adapters never raise for an ordinary delivery failure and never put a secret
(bot token, Apprise URL, push subscription) in an error message or log line.
"""
from __future__ import annotations

import asyncio
import html as _html
import logging
from typing import Awaitable, Callable, Optional

from app.services.notifications.notification_router import (
    ChannelConfig,
    DeliveryResult,
    Notification,
)

log = logging.getLogger(__name__)


# ── in-app (WebSocket notification centre) ───────────────────────────────────
def _stream_publish(channel: str, message: dict) -> int:
    from app.api.v1.endpoints.stream import stream_manager

    return stream_manager.publish(channel, message)


def stream_channel(uid: str) -> str:
    return f"notifications:{uid}"


class InAppChannel:
    """Expose the durable outbox item in the notification centre and push to open tabs.

    The outbox row is committed before delivery. REST can show it later, so a
    missing open tab is not a failed notification delivery.
    """

    kind = "in_app"

    def __init__(self, publish: Optional[Callable[[str, dict], int]] = None) -> None:
        self._publish = publish or _stream_publish

    def availability(self, channel: ChannelConfig, uid: str) -> tuple[bool, str]:
        return True, "Shown in the bell menu while Sterling is open"

    async def send(self, channel: ChannelConfig, n: Notification, *, test: bool = False) -> DeliveryResult:
        frame = {"type": "notification", "notification": n.as_dict()}
        accepted = self._publish(stream_channel(n.uid), frame)
        if accepted > 0:
            return DeliveryResult(True)
        if test:
            return DeliveryResult(False, "no Sterling tab is open")
        # The alert is already durable and appears in the REST-backed centre
        # when the user next opens Sterling; websocket delivery is optional.
        return DeliveryResult(True)


# ── Telegram (existing bot and per-user targets) ─────────────────────────────
def render_telegram_html(n: Notification) -> str:
    esc = _html.escape
    icon = {"CRITICAL": "🔴", "WARNING": "🟠"}.get(n.severity, "🔵")
    return "\n".join([
        f"{icon} <b>{esc(n.severity)} · {esc(n.title)}</b>",
        esc(n.what_happened),
        f"<b>New trading:</b> {esc(n.blocked_text())}",
        f"<b>Affected:</b> {esc(n.affected_text())}",
        f"<b>Do this:</b> {esc(n.next_action)}",
    ])


async def _telegram_send_legacy(html: str) -> bool:
    from app.services.notifications import telegram as tg
    from app.services.notifications.telegram_bot import _send

    response = await _send(html, str(tg.TELEGRAM_CHAT_ID))
    return bool((response or {}).get("ok"))


async def _telegram_send_target(target, html: str) -> bool:
    if getattr(target, 'user_bot_route', False):
        from app.services.notifications import telegram_user_bot
        return bool(await telegram_user_bot.send_private(
            target.owner_uid, html, 'alerts', html=True, require_cutover=True))
    from app.services.notifications import kite_telegram_store as kts
    return bool(await kts.send_via(target.bot_token, target.chat_id, html))


def _telegram_destinations(uid: str) -> tuple[list, bool]:
    from app.core.auth import DEFAULT_USER_ID
    from app.services.notifications import kite_telegram_store as kts
    from app.services.notifications import telegram as tg

    from app.services.notifications import telegram_user_alert_route as route
    targets, migrated, _ = route.effective_targets(uid, kts)
    legacy = (not migrated and uid == DEFAULT_USER_ID
              and not targets and bool(tg.TELEGRAM_TOKEN and tg.TELEGRAM_CHAT_ID))
    return targets, legacy


def _lifecycle_state(event_id: str) -> dict:
    from app.services.notifications import telegram_lifecycle

    return telegram_lifecycle.delivery_state(event_id)


class TelegramChannel:
    """Telegram through the existing client.

    A notification mirrored from the Telegram lifecycle outbox is already being
    sent (with retries) by that outbox; this channel then only observes its
    delivery state, so no message is ever sent twice.
    """

    kind = "telegram"

    def __init__(
        self,
        destinations: Optional[Callable[[str], tuple[list, bool]]] = None,
        send_legacy: Optional[Callable[[str], Awaitable[bool]]] = None,
        send_target: Optional[Callable[[object, str], Awaitable[bool]]] = None,
        lifecycle_state: Optional[Callable[[str], dict]] = None,
    ) -> None:
        self._destinations = destinations or _telegram_destinations
        self._send_legacy = send_legacy or _telegram_send_legacy
        self._send_target = send_target or _telegram_send_target
        self._lifecycle_state = lifecycle_state or _lifecycle_state

    def availability(self, channel: ChannelConfig, uid: str) -> tuple[bool, str]:
        targets, legacy = self._destinations(uid)
        if targets:
            return True, f"{len(targets)} Telegram destination(s)"
        if legacy:
            return True, "Primary Telegram bot"
        return False, "No Telegram destination is configured"

    async def send(self, channel: ChannelConfig, n: Notification, *, test: bool = False) -> DeliveryResult:
        if not test and "telegram" in n.delegated:
            if n.source == "telegram_lifecycle" and n.source_ref:
                state = await asyncio.to_thread(self._lifecycle_state, n.source_ref)
                if state.get("state") == "delivered":
                    return DeliveryResult(True)
                if state.get("state") in {"expired", "missing"}:
                    return DeliveryResult(False, "Telegram outbox gave up on this alert")
                available, reason = await asyncio.to_thread(self.availability, channel, n.uid)
                if not available and not n.critical:
                    return DeliveryResult(False, reason, skipped=True)
                return DeliveryResult(False, "waiting for the Telegram alert worker"
                                      + ("" if available else f" ({reason})"), waiting=True)
            return DeliveryResult(False, "sent by the strategy's own Telegram outbox", skipped=True)
        targets, legacy = await asyncio.to_thread(self._destinations, n.uid)
        if not targets and not legacy:
            return DeliveryResult(False, "No Telegram destination is configured")
        html = render_telegram_html(n)
        delivered = 0
        from app.services.notifications import telegram_legacy_delivery_guard as guard
        if legacy:
            try:
                async with guard.legacy_send(n.uid) as permitted:
                    if permitted:
                        delivered += int(await self._send_legacy(html))
            except Exception as exc:  # noqa: BLE001
                log.warning('Telegram notification (primary bot) failed: %s', type(exc).__name__)
        for target in targets:
            try:
                if getattr(target, 'user_bot_route', False):
                    delivered += int(await self._send_target(target, html))
                else:
                    async with guard.legacy_send(n.uid) as permitted:
                        if permitted:
                            delivered += int(await self._send_target(target, html))
            except Exception as exc:  # noqa: BLE001
                log.warning('Telegram notification target failed: %s', type(exc).__name__)
        if delivered:
            return DeliveryResult(True)
        return DeliveryResult(False, "Telegram rejected the message")


# ── Web Push (VAPID: browser, installed PWA, phone home screen) ─────────────
def _push_config(uid: str) -> dict:
    from app.services.notifications import web_push

    return web_push.config(uid)


def _push_enabled_devices(uid: str) -> int:
    return sum(1 for d in _push_devices(uid) if d.get("enabled"))


def _push_devices(uid: str) -> list[dict]:
    from app.services.notifications import web_push

    return web_push.devices(uid)


async def _push_send(uid: str, event_key: str, title: str, body: str, *, force: bool) -> int:
    from app.services.notifications import web_push

    return await web_push.send(uid, event_key, title, body, "alerts", force=force)


def _push_already_delivered(event_key: str) -> bool:
    from app.services import db
    from app.services.notifications import web_push

    with db._conn() as c:
        web_push.init(c)
        return c.execute("SELECT 1 FROM push_deliveries WHERE event_key=? LIMIT 1", (event_key,)).fetchone() is not None


class WebPushChannel:
    """Reuses the existing VAPID keys, devices and pywebpush sender."""

    kind = "web_push"

    def __init__(self, config=None, devices=None, send=None, already_delivered=None) -> None:
        self._config = config or _push_config
        self._devices = devices or _push_enabled_devices
        self._sender = send or _push_send
        self._already = already_delivered or _push_already_delivered

    def availability(self, channel: ChannelConfig, uid: str) -> tuple[bool, str]:
        count = self._devices(uid)
        if not count:
            return False, "No browser or phone is registered (Settings → Push notifications)"
        if not self._config(uid).get("enabled"):
            return False, "Push notifications are switched off"
        return True, f"{count} device(s)"

    @staticmethod
    def event_key(n: Notification) -> str:
        # Shares the key the push worker uses for the same lifecycle event, so a
        # phone never shows the alert twice.
        if n.source == "telegram_lifecycle" and n.source_ref:
            return "alert:" + n.source_ref
        return "notify:" + n.notification_id

    async def send(self, channel: ChannelConfig, n: Notification, *, test: bool = False) -> DeliveryResult:
        devices = await asyncio.to_thread(self._devices, n.uid)
        if not devices:
            reason = "No browser or phone is registered"
            return DeliveryResult(False, reason, skipped=not test)
        cfg = await asyncio.to_thread(self._config, n.uid)
        if not test and not cfg.get("enabled"):
            if n.critical:
                return DeliveryResult(False, "Push notifications are switched off")
            return DeliveryResult(False, "Push notifications are switched off", skipped=True)
        if not test and not n.critical and not cfg.get("alerts", True):
            return DeliveryResult(False, "Alert pushes are switched off", skipped=True)
        key = ("test:" if test else "") + self.event_key(n)
        body = f"{n.what_happened}\nNew trading: {n.blocked_text()} · Do this: {n.next_action}"
        # CRITICAL ignores quiet hours; that is what CRITICAL means.
        count = await self._sender(n.uid, key, n.headline(), body, force=bool(test or n.critical))
        if count > 0:
            return DeliveryResult(True)
        if not test and await asyncio.to_thread(self._already, key):
            return DeliveryResult(True)
        return DeliveryResult(False, "No device accepted the push")


# ── Apprise (100+ services by URL) ───────────────────────────────────────────
def _import_apprise():
    try:
        import apprise  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    return apprise


class AppriseChannel:
    """Any service Apprise supports, configured by URL.

    Imported lazily: without the package the API still starts and this channel
    reports itself unavailable.
    """

    kind = "apprise"

    def __init__(self, module_loader: Optional[Callable[[], object]] = None) -> None:
        self._load = module_loader or _import_apprise

    def availability(self, channel: ChannelConfig, uid: str) -> tuple[bool, str]:
        apprise = self._load()
        if apprise is None:
            return False, "Apprise is not installed (pip install apprise)"
        if not channel.url:
            return False, "No URL saved"
        try:
            if apprise.Apprise.instantiate(channel.url) is None:
                return False, "Apprise does not recognise this URL"
        except Exception:  # noqa: BLE001
            return False, "Apprise does not recognise this URL"
        return True, "Ready"

    async def send(self, channel: ChannelConfig, n: Notification, *, test: bool = False) -> DeliveryResult:
        apprise = self._load()
        if apprise is None:
            return DeliveryResult(False, "Apprise is not installed")
        if not channel.url:
            return DeliveryResult(False, "No URL saved")

        def deliver() -> DeliveryResult:
            # Sterling ships no third-party art: no Apprise default icons or logo,
            # and the sender is named Sterling.
            asset_cls = getattr(apprise, "AppriseAsset", None)
            client = apprise.Apprise(asset=asset_cls(app_id="Sterling", app_desc="Sterling", app_url="",
                                                      image_url_mask="", image_url_logo="", image_path_mask="")) \
                if asset_cls else apprise.Apprise()
            if not client.add(channel.url):
                return DeliveryResult(False, "Apprise does not recognise this URL")
            notify_type = {
                "CRITICAL": getattr(apprise.NotifyType, "FAILURE", "failure"),
                "WARNING": getattr(apprise.NotifyType, "WARNING", "warning"),
            }.get(n.severity, getattr(apprise.NotifyType, "INFO", "info"))
            ok = client.notify(title=n.headline(), body=n.body_text(), notify_type=notify_type)
            return DeliveryResult(True) if ok else DeliveryResult(False, "The service rejected the message")

        return await asyncio.to_thread(deliver)


def default_adapters() -> dict:
    return {
        "in_app": InAppChannel(),
        "telegram": TelegramChannel(),
        "web_push": WebPushChannel(),
        "apprise": AppriseChannel(),
    }
