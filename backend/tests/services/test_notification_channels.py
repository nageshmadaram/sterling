"""Channel adapters with fakes (no network), the doctor check, and the HTTP surface."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth import UserContext, get_current_user
from app.services import db
from app.services.notifications import channels as ch
from app.services.notifications import notification_router as nr
from app.services.notifications.notification_router import ChannelConfig, Notification


@pytest.fixture(autouse=True)
def notify_db(tmp_path, monkeypatch):
    path = str(tmp_path / "channels.db")
    monkeypatch.setenv("STERLING_DB_PATH", path)
    monkeypatch.setenv("STERLING_ALERTS_IN_TESTS", "1")
    monkeypatch.delenv("STERLING_NOTIFY_URLS", raising=False)
    monkeypatch.setattr(db, "_DB_PATH", path)
    monkeypatch.setattr(db, "_available", True)
    db.init()
    from app.services.auth import user_store
    user_store._init_table()  # same migration sequence as production startup
    nr._initialised_paths.clear()
    nr.notification_router.reset_for_tests()
    yield
    nr.notification_router.reset_for_tests()


def _n(severity="CRITICAL", **kw):
    base = dict(
        notification_id="NTF-1", uid="default", severity=severity, category="control",
        title="Kill switch engaged", what_happened="Operator pressed it <now>",
        trading_blocked=True, affected=("NIFTY",), next_action="Check the broker app",
        dedupe_key="k", created_at_ms=1,
    )
    base.update(kw)
    return Notification(**base)


def _cfg(kind, **kw):
    return ChannelConfig(channel_id=kw.pop("channel_id", kind), kind=kind, **kw)


# ── in-app ───────────────────────────────────────────────────────────────────
async def test_in_app_publishes_to_the_users_stream_channel():
    published = []
    adapter = ch.InAppChannel(publish=lambda c, m: published.append((c, m)) or 1)
    result = await adapter.send(_cfg("in_app"), _n())
    assert result.ok
    channel, frame = published[0]
    assert channel == "notifications:default" and frame["type"] == "notification"
    assert frame["notification"]["trading_blocked"] is True
    assert not (await ch.InAppChannel(publish=lambda c, m: 0).send(_cfg("in_app"), _n())).ok


# ── telegram ─────────────────────────────────────────────────────────────────
async def test_telegram_sends_four_line_html_to_every_destination():
    sent = []

    async def send_target(target, html):
        sent.append((target.id, html))
        return target.id == "good"

    adapter = ch.TelegramChannel(
        destinations=lambda uid: ([SimpleNamespace(id="good"), SimpleNamespace(id="bad")], False),
        send_target=send_target,
    )
    result = await adapter.send(_cfg("telegram"), _n())
    assert result.ok and len(sent) == 2
    html = sent[0][1]
    assert "New trading:</b> BLOCKED" in html and "Do this:</b> Check the broker app" in html
    assert "&lt;now&gt;" in html  # escaped


async def test_telegram_without_destination_fails_and_reports_unavailable():
    adapter = ch.TelegramChannel(destinations=lambda uid: ([], False))
    assert adapter.availability(_cfg("telegram"), "default") == (False, "No Telegram destination is configured")
    result = await adapter.send(_cfg("telegram"), _n())
    assert not result.ok and "No Telegram destination" in result.error


async def test_telegram_delegated_non_critical_without_destination_is_skipped():
    adapter = ch.TelegramChannel(destinations=lambda uid: ([], False),
                                 lifecycle_state=lambda e: {"state": "pending"})
    n = _n(severity="INFO", source="telegram_lifecycle", source_ref="TGL-1", delegated=("telegram",))
    assert (await adapter.send(_cfg("telegram"), n)).skipped
    crit = _n(source="telegram_lifecycle", source_ref="TGL-1", delegated=("telegram",))
    assert (await adapter.send(_cfg("telegram"), crit)).waiting
    snapback = _n(source="snapback", delegated=("telegram",))
    assert (await adapter.send(_cfg("telegram"), snapback)).skipped  # its own outbox sends it


# ── web push ─────────────────────────────────────────────────────────────────
async def test_web_push_critical_forces_past_quiet_hours_and_shares_lifecycle_key():
    calls = []

    async def send(uid, key, title, body, *, force):
        calls.append((key, title, force))
        return 1

    adapter = ch.WebPushChannel(config=lambda uid: {"enabled": True, "alerts": True},
                                devices=lambda uid: 2, send=send, already_delivered=lambda k: False)
    n = _n(source="telegram_lifecycle", source_ref="TGL-9")
    assert (await adapter.send(_cfg("web_push"), n)).ok
    assert calls == [("alert:TGL-9", "[CRITICAL] Kill switch engaged", True)]


async def test_web_push_respects_switches_for_non_critical_and_reports_no_devices():
    async def send(*a, **k):
        return 0

    off = ch.WebPushChannel(config=lambda uid: {"enabled": False}, devices=lambda uid: 1, send=send,
                            already_delivered=lambda k: False)
    assert (await off.send(_cfg("web_push"), _n(severity="INFO"))).skipped
    assert not (await off.send(_cfg("web_push"), _n())).skipped  # CRITICAL is a failure, retried
    none = ch.WebPushChannel(config=lambda uid: {"enabled": True}, devices=lambda uid: 0, send=send)
    assert none.availability(_cfg("web_push"), "default")[0] is False
    assert "No browser" in (await none.send(_cfg("web_push"), _n())).error
    dup = ch.WebPushChannel(config=lambda uid: {"enabled": True}, devices=lambda uid: 1, send=send,
                            already_delivered=lambda k: True)
    assert (await dup.send(_cfg("web_push"), _n())).ok  # the push worker already delivered it


# ── apprise ──────────────────────────────────────────────────────────────────
class FakeApprise:
    instances = []

    class NotifyType:
        INFO, WARNING, FAILURE = "info", "warning", "failure"

    class AppriseAsset:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class Apprise:
        @staticmethod
        def instantiate(url):
            return object() if url.startswith("ntfy://") else None

        def __init__(self, asset=None):
            self.asset = asset
            self.urls, self.sent = [], []
            FakeApprise.instances.append(self)

        def add(self, url):
            self.urls.append(url)
            return url.startswith("ntfy://")

        def notify(self, *, title, body, notify_type):
            self.sent.append((title, body, notify_type))
            return True


async def test_apprise_sends_title_body_and_severity_type():
    FakeApprise.instances.clear()
    adapter = ch.AppriseChannel(module_loader=lambda: FakeApprise)
    cfg = _cfg("apprise", channel_id="apprise:x", url="ntfy://ntfy.sh/topic")
    assert adapter.availability(cfg, "default") == (True, "Ready")
    assert (await adapter.send(cfg, _n())).ok
    title, body, kind = FakeApprise.instances[-1].sent[0]
    assert title == "[CRITICAL] Kill switch engaged" and kind == "failure"
    # No third-party icons or logo ride along; the sender is Sterling.
    asset = FakeApprise.instances[-1].asset.kwargs
    assert asset["app_id"] == "Sterling"
    assert asset["image_url_mask"] == asset["image_url_logo"] == asset["image_path_mask"] == ""
    assert "New trading: BLOCKED" in body and "Affected: NIFTY" in body
    bad = _cfg("apprise", channel_id="apprise:y", url="zzz://nope")
    assert adapter.availability(bad, "default")[0] is False
    assert not (await adapter.send(bad, _n())).ok


async def test_apprise_missing_package_reports_unavailable_not_crash():
    adapter = ch.AppriseChannel(module_loader=lambda: None)
    cfg = _cfg("apprise", url="ntfy://ntfy.sh/topic")
    assert adapter.availability(cfg, "default") == (False, "Apprise is not installed (pip install apprise)")
    assert (await adapter.send(cfg, _n())).error == "Apprise is not installed"


# ── doctor ───────────────────────────────────────────────────────────────────
def _doctor_check():
    from app.core.operator_report import lane_doctor_checks

    return next(c for c in lane_doctor_checks() if c.name == "notification_channels")


def _fake_router(monkeypatch, telegram_available):
    fake = {
        "in_app": ch.InAppChannel(publish=lambda c, m: 1),
        "telegram": ch.TelegramChannel(destinations=lambda uid: ([], telegram_available),
                                       send_legacy=_ok),
        "web_push": ch.WebPushChannel(config=lambda uid: {"enabled": False}, devices=lambda uid: 0),
        "apprise": ch.AppriseChannel(module_loader=lambda: FakeApprise),
    }
    monkeypatch.setattr(nr.notification_router, "_adapters", fake)
    monkeypatch.setattr(nr, "known_uids", lambda: ["default"])


async def _ok(html):
    return True


def test_doctor_fails_when_no_channel_can_deliver_critical(monkeypatch):
    _fake_router(monkeypatch, telegram_available=False)
    check = _doctor_check()
    assert check.passed is False and "no channel can deliver a CRITICAL" in check.detail


async def test_doctor_fails_until_a_channel_has_delivered_then_passes(monkeypatch):
    _fake_router(monkeypatch, telegram_available=True)
    check = _doctor_check()
    assert check.passed is False and "none has delivered" in check.detail
    assert (await nr.notification_router.send_test("default", "telegram")).ok
    check = _doctor_check()
    assert check.passed is True
    assert "telegram[default] ready, last delivered 0m ago" in check.detail


def test_doctor_lists_env_apprise_without_leaking_its_secret(monkeypatch):
    monkeypatch.setenv("STERLING_NOTIFY_URLS", "ntfy://ntfy.sh/very-secret-topic")
    _fake_router(monkeypatch, telegram_available=False)
    check = _doctor_check()
    assert "very-secret" not in check.detail and "env:1:" in check.detail


# ── HTTP surface ─────────────────────────────────────────────────────────────
@pytest.fixture
def client(monkeypatch):
    from app.api.v1.endpoints import notifications as ep

    _fake_router(monkeypatch, telegram_available=True)
    state = {"admin": True}

    def require(user, section, action=None, resource_id="own", *, administrator_only=False):
        if administrator_only and not state["admin"]:
            from fastapi import HTTPException
            raise HTTPException(403, "administrator only")

    monkeypatch.setattr(ep, "require_configuration", require)
    monkeypatch.setattr(ep, "_is_administrator", lambda user: state["admin"])
    app = FastAPI()
    app.include_router(ep.router, prefix="/api/v1/auth")
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="default", username="op")
    c = TestClient(app)
    c.state = state
    return c


def test_endpoints_list_ack_and_counts(client):
    nid = nr.notification_router.emit("default", severity="CRITICAL", title="Halt", what_happened="x",
                                      trading_blocked=True, dedupe_key="h")
    body = client.get("/api/v1/auth/notifications").json()
    assert body["critical_unacknowledged"] == 1 and body["items"][0]["id"] == nid
    assert body["items"][0]["deliveries"]
    assert client.post("/api/v1/auth/notifications/ack", json={}).status_code == 422
    acked = client.post("/api/v1/auth/notifications/ack", json={"ids": [nid]}).json()
    assert acked["acknowledged"] == 1 and acked["critical_unacknowledged"] == 0


def test_endpoints_channel_crud_test_and_masking(client):
    created = client.post("/api/v1/auth/notifications/channels",
                          json={"url": "ntfy://ntfy.sh/secret-topic-123", "min_severity": "WARNING"})
    assert created.status_code == 200, created.text
    item = created.json()
    assert item["kind"] == "apprise" and "secret-topic" not in created.text and item["removable"]
    cid = item["id"]
    tested = client.post(f"/api/v1/auth/notifications/channels/{cid}/test").json()
    assert tested == {"delivered": True, "detail": "Delivered"}
    listed = client.get("/api/v1/auth/notifications/channels").json()
    assert "secret-topic" not in str(listed) and listed["critical_ready"] is True
    updated = client.put(f"/api/v1/auth/notifications/channels/{cid}",
                         json={"enabled": False, "min_severity": "CRITICAL", "categories": ["risk"]}).json()
    assert updated["enabled"] is False and updated["min_severity"] == "CRITICAL"
    builtin = client.put("/api/v1/auth/notifications/channels/web_push",
                         json={"enabled": True, "min_severity": "WARNING"}).json()
    assert builtin["min_severity"] == "WARNING"
    assert client.delete("/api/v1/auth/notifications/channels/telegram").status_code == 409
    assert client.delete(f"/api/v1/auth/notifications/channels/{cid}").json() == {"removed": True}
    assert client.post("/api/v1/auth/notifications/channels",
                       json={"url": "has space://x"}).status_code == 422


def test_endpoints_adding_a_url_requires_the_administrator(client):
    client.state["admin"] = False
    r = client.post("/api/v1/auth/notifications/channels", json={"url": "ntfy://ntfy.sh/topic"})
    assert r.status_code == 403
