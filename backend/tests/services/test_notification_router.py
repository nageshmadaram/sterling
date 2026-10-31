"""Universal notification router: filters, dedupe, retries, and no silent CRITICAL loss."""
from __future__ import annotations

import json

import pytest

from app.services import db
from app.services.notifications import notification_router as nr
from app.services.notifications import telegram_lifecycle as lifecycle
from app.services.notifications.notification_router import (
    ChannelConfig,
    DeliveryResult,
    NotificationRouter,
)


class FakeAdapter:
    def __init__(self, kind, results=None, available=(True, "ok")):
        self.kind = kind
        self.results = list(results or [])
        self.default = DeliveryResult(True)
        self.sent = []
        self.available = available

    def availability(self, channel, uid):
        return self.available

    async def send(self, channel, n, *, test=False):
        self.sent.append((channel.channel_id, n.notification_id, n.severity, test))
        return self.results.pop(0) if self.results else self.default


@pytest.fixture(autouse=True)
def notify_db(tmp_path, monkeypatch):
    path = str(tmp_path / "notify.db")
    monkeypatch.setenv("STERLING_DB_PATH", path)
    monkeypatch.setenv("STERLING_ALERTS_IN_TESTS", "1")
    monkeypatch.delenv("STERLING_NOTIFY_URLS", raising=False)
    monkeypatch.delenv("STERLING_NOTIFY_MIN_SEVERITY", raising=False)
    monkeypatch.delenv("STERLING_NOTIFY_UID", raising=False)
    monkeypatch.setattr(db, "_DB_PATH", path)
    monkeypatch.setattr(db, "_available", True)
    db.init()
    nr._initialised_paths.clear()
    lifecycle._initialised_paths.discard(path)
    lifecycle.clear_for_tests()
    nr.notification_router.reset_for_tests()
    yield
    nr.notification_router.reset_for_tests()


@pytest.fixture
def fakes():
    return {k: FakeAdapter(k) for k in ("in_app", "telegram", "web_push", "apprise")}


@pytest.fixture
def router(fakes):
    return NotificationRouter(adapters=fakes)


def _emit(router, key="k1", severity="CRITICAL", uid="default", **kw):
    kw.setdefault("title", "Kill switch engaged")
    kw.setdefault("what_happened", "Operator pressed the kill switch")
    kw.setdefault("category", "control")
    return router.emit(uid, severity=severity, dedupe_key=key, trading_blocked=True, **kw)


def _deliveries(nid):
    with nr._conn() as c:
        return {r["channel_id"]: dict(r) for r in c.execute(
            "SELECT * FROM notification_deliveries WHERE notification_id=?", (nid,))}


def _outbox(nid):
    with nr._conn() as c:
        return dict(c.execute("SELECT * FROM notification_outbox WHERE notification_id=?", (nid,)).fetchone())


def test_notification_carries_the_four_runbook_fields(router):
    nid = _emit(router, affected=["NIFTY 24500 CE"], next_action="Check the broker app")
    item = router.list_for(["default"])[0]
    assert item["id"] == nid
    assert item["what_happened"] == "Operator pressed the kill switch"
    assert item["trading_blocked"] is True
    assert item["affected"] == ["NIFTY 24500 CE"]
    assert item["next_action"] == "Check the broker app"
    n = nr._row_to_notification(_row(nid))
    body = n.body_text()
    assert "New trading: BLOCKED" in body and "Affected: NIFTY 24500 CE" in body and "Do this:" in body


def _row(nid):
    with nr._conn() as c:
        return c.execute("SELECT * FROM notification_outbox WHERE notification_id=?", (nid,)).fetchone()


def test_missing_next_action_gets_a_safe_default_and_unknown_blocked_is_said(router):
    nid = router.emit("default", severity="WARNING", title="x", what_happened="y", dedupe_key="d")
    n = nr._row_to_notification(_row(nid))
    assert n.next_action and n.blocked_text().startswith("unknown")
    assert n.affected_text() == "none identified"


def test_dedupe_key_suppresses_repeat(router):
    assert _emit(router, key="same")
    assert _emit(router, key="same") is None
    assert len(router.list_for(["default"])) == 1


def test_severity_and_category_filters_per_channel(router):
    nr.save_channel("default", kind="telegram", min_severity="WARNING")
    nr.save_channel("default", kind="web_push", categories=["risk"])
    info = _emit(router, key="info", severity="INFO")
    risk = _emit(router, key="risk", severity="WARNING", category="risk")
    assert set(_deliveries(info)) == {"in_app"}
    assert set(_deliveries(risk)) == {"in_app", "telegram", "web_push"}


def test_disabled_in_app_still_shows_critical(router):
    nr.save_channel("default", kind="in_app", enabled=False)
    assert "in_app" not in _deliveries(_emit(router, key="i", severity="INFO"))
    assert "in_app" in _deliveries(_emit(router, key="c", severity="CRITICAL"))


async def test_dispatch_delivers_and_completes(router, fakes):
    nid = _emit(router, severity="INFO")
    assert await router.dispatch_due() == 3
    assert {d["state"] for d in _deliveries(nid).values()} == {"delivered"}
    row = _outbox(nid)
    assert row["completed"] == 1 and row["first_delivered_ms"] > 0


async def test_failures_retry_with_backoff_then_info_gives_up(router, fakes):
    for f in fakes.values():
        f.default = DeliveryResult(False, "down")
    nid = _emit(router, severity="INFO")
    now = nr._now_ms()
    await router.dispatch_due(now)
    d = _deliveries(nid)["telegram"]
    assert d["state"] == "pending" and d["attempts"] == 1 and d["next_attempt_ms"] >= now + 30_000
    # Not due yet: nothing re-sent.
    before = len(fakes["telegram"].sent)
    await router.dispatch_due(now + 1000)
    assert len(fakes["telegram"].sent) == before
    await router.dispatch_due(now + 10 * 60_000)
    await router.dispatch_due(now + 60 * 60_000)
    assert _deliveries(nid)["telegram"]["state"] == "failed"
    assert _outbox(nid)["completed"] == 1


async def test_critical_never_gives_up_and_escalates_when_nothing_delivered(router, fakes, monkeypatch, caplog):
    monkeypatch.setenv("STERLING_NOTIFY_ESCALATE_AFTER_S", "60")
    for f in fakes.values():
        f.default = DeliveryResult(False, "down")
    nid = _emit(router, severity="CRITICAL")
    t0 = _outbox(nid)["created_at_ms"]
    for step in range(1, 12):
        await router.dispatch_due(t0 + step * 130_000)
    d = _deliveries(nid)["telegram"]
    assert d["state"] == "pending" and d["attempts"] >= 10  # never terminal
    row = _outbox(nid)
    assert row["completed"] == 0 and row["escalations"] >= 1 and row["escalated_at_ms"] > 0
    assert "CRITICAL alert undelivered on every channel" in caplog.text
    # And it never ages out, even after a week.
    await router.dispatch_due(t0 + 8 * 24 * 3600 * 1000)
    assert _outbox(nid)["completed"] == 0
    assert router.counts(["default"])["critical_unacknowledged"] == 1


async def test_escalation_retries_terminal_channels_and_newly_added_ones(router, fakes, monkeypatch):
    monkeypatch.setenv("STERLING_NOTIFY_ESCALATE_AFTER_S", "60")
    fakes["web_push"].default = DeliveryResult(False, "off", skipped=True)
    for k in ("in_app", "telegram"):
        fakes[k].default = DeliveryResult(False, "down")
    nid = _emit(router)
    t0 = _outbox(nid)["created_at_ms"]
    await router.dispatch_due(t0 + 1000)
    assert _deliveries(nid)["web_push"]["state"] == "skipped"
    nr.save_channel("default", kind="apprise", url="ntfy://ntfy.sh/sterling-test-topic")
    await router.dispatch_due(t0 + 61_000)
    deliveries = _deliveries(nid)
    assert any(cid.startswith("apprise:") and d["state"] == "delivered" for cid, d in deliveries.items())
    assert _outbox(nid)["first_delivered_ms"] > 0


async def test_non_critical_expires_after_a_week(router, fakes):
    for f in fakes.values():
        f.default = DeliveryResult(False, "down", waiting=True)
    nid = _emit(router, severity="WARNING")
    t0 = _outbox(nid)["created_at_ms"]
    await router.dispatch_due(t0 + 8 * 24 * 3600 * 1000)
    assert _outbox(nid)["completed"] == 1
    assert {d["last_error"] for d in _deliveries(nid).values()} == {"expired undelivered"}


async def test_acknowledge_stops_escalation_and_pending_retries(router, fakes, monkeypatch):
    monkeypatch.setenv("STERLING_NOTIFY_ESCALATE_AFTER_S", "60")
    for f in fakes.values():
        f.default = DeliveryResult(False, "down")
    nid = _emit(router)
    assert router.acknowledge(["default"], [nid], "op") == 1
    assert {d["state"] for d in _deliveries(nid).values()} == {"skipped"}
    t0 = _outbox(nid)["created_at_ms"]
    await router.dispatch_due(t0 + 10 * 60_000)
    row = _outbox(nid)
    assert row["escalations"] == 0 and row["completed"] == 1 and row["acknowledged_by"] == "op"
    assert router.counts(["default"]) == {"unacknowledged": 0, "critical_unacknowledged": 0}


def test_acknowledge_cannot_touch_another_users_notifications(router):
    nid = _emit(router, uid="alice")
    assert router.acknowledge(["bob"], [nid], "bob") == 0
    assert router.acknowledge(["bob"], None, "bob") == 0
    assert _outbox(nid)["acknowledged_at_ms"] == 0


async def test_lifecycle_mirror_delegates_telegram_and_observes_its_delivery(monkeypatch):
    from app.services.notifications.channels import TelegramChannel

    state = {"state": "pending"}
    telegram = TelegramChannel(
        destinations=lambda uid: ([], True),
        send_legacy=lambda html: pytest.fail("must not send a duplicate"),
        lifecycle_state=lambda event_id: dict(state),
    )
    adapters = {k: FakeAdapter(k) for k in ("in_app", "web_push", "apprise")}
    adapters["telegram"] = telegram
    router = NotificationRouter(adapters=adapters)
    monkeypatch.setattr(nr, "notification_router", router)
    event_id = lifecycle.enqueue(
        "default", dedupe_key="halt:1", strategy="Sterling", event_type="DAILY LOSS HALT",
        title="ALL STRATEGIES", detail="Limit ₹5,000", severity="CRITICAL",
    )
    assert event_id
    item = router.list_for(["default"])[0]
    assert item["category"] == "risk" and item["trading_blocked"] is True
    assert item["affected"] == ["all strategies"] and "Do not raise the limit" in item["next_action"]
    nid = item["id"]
    await router.dispatch_due()
    assert _deliveries(nid)["telegram"]["state"] == "pending"
    state["state"] = "delivered"
    await router.dispatch_due(nr._now_ms() + 31_000)
    assert _deliveries(nid)["telegram"]["state"] == "delivered"


async def test_database_down_holds_alert_in_memory_and_delivers_via_env_apprise(router, fakes, monkeypatch, tmp_path):
    monkeypatch.setenv("STERLING_NOTIFY_URLS", "ntfy://ntfy.sh/a-topic-name, discord://id/tokenvalue")
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "gone" / "missing.db"))
    nr._initialised_paths.clear()
    nid = router.emit("default", severity="CRITICAL", category="storage", title="Database unavailable",
                      what_happened="SQLite cannot be written", trading_blocked=True, dedupe_key="db-down")
    assert nid and router.spooled()
    assert router.counts  # visible API still works for the spool
    sent = await router.dispatch_due()
    assert sent >= 2  # both env URLs (in_app too)
    assert {c for c, *_ in fakes["apprise"].sent} == {c.channel_id for c in nr.env_channels()}


def test_env_urls_split_and_mask_never_leak_secrets(monkeypatch):
    raw = "tgram://123:SECRETTOKEN/456, mailto://u:pw@x.com?to=a@x.com,b@y.com ntfy://ntfy.sh/topic"
    assert nr.split_urls(raw) == [
        "tgram://123:SECRETTOKEN/456", "mailto://u:pw@x.com?to=a@x.com,b@y.com", "ntfy://ntfy.sh/topic",
    ]
    monkeypatch.setenv("STERLING_NOTIFY_URLS", raw)
    monkeypatch.setenv("STERLING_NOTIFY_MIN_SEVERITY", "warning")
    channels = nr.env_channels()
    assert [c.min_severity for c in channels] == ["WARNING"] * 3
    assert all("SECRET" not in c.label and "pw@" not in c.label for c in channels)
    assert "SECRET" not in repr(channels[0])
    assert nr.mask_url("discord://webhookid/abcdefghijklmnop") == "discord://•••mnop"
    assert nr.mask_url("nonsense") == "•••"


def test_saved_url_is_encrypted_at_rest_and_only_returned_masked(router):
    cid = nr.save_channel("default", url="slack://TokenA/TokenB/TokenC/#chan", label="Ops Slack")
    with nr._conn() as c:
        stored = c.execute("SELECT url_enc FROM notification_channels WHERE channel_id=?", (cid,)).fetchone()[0]
    assert "TokenA" not in stored
    status = next(c for c in router.channel_status("default") if c["id"] == cid)
    assert "TokenA" not in json.dumps(status) and status["masked_url"].startswith("slack://•••")
    assert nr.delete_channel("default", cid) is True
    with pytest.raises(ValueError):
        nr.delete_channel("default", "telegram")
    with pytest.raises(ValueError):
        nr.save_channel("default", url="not a url")


def test_apprise_channels_belong_to_their_owner(router):
    nr.save_channel("alice", url="ntfy://ntfy.sh/alice-topic")
    bob = _emit(router, uid="bob", key="b")
    alice = _emit(router, uid="alice", key="a")
    assert not any(c.startswith("apprise:") for c in _deliveries(bob))
    assert any(c.startswith("apprise:") for c in _deliveries(alice))


async def test_send_test_records_last_success(router, fakes):
    result = await router.send_test("default", "telegram")
    assert result.ok and fakes["telegram"].sent[-1][3] is True
    status = {c["id"]: c for c in router.channel_status("default")}
    assert status["telegram"]["last_success_ms"] > 0 and status["telegram"]["critical_capable"]
    with pytest.raises(KeyError):
        await router.send_test("default", "apprise:nope")


def test_emit_never_raises_and_is_muted_in_tests_unless_opted_in(router, monkeypatch):
    assert router.emit("", severity="CRITICAL", title="x", what_happened="y", dedupe_key="k") is None
    monkeypatch.delenv("STERLING_ALERTS_IN_TESTS")
    assert _emit(router, key="muted") is None


async def test_snapback_storage_failure_is_routed_with_runbook_action(router, fakes, monkeypatch):
    from app.services.snapback_alerts import OperationalAlert, OutboxAlertSink

    monkeypatch.setattr(nr, "notification_router", router)

    class Outbox:
        def enqueue(self, alert, **kw):
            raise RuntimeError("database is locked")

    sink = OutboxAlertSink(Outbox(), trading_session="2026-10-30", direct_fallback=lambda a: True)
    sink.send(OperationalAlert(code="database_unavailable", severity="CRITICAL",
                               title="Database unavailable", message="SQLite cannot be written"))
    item = router.list_for(["default"])[0]
    assert item["category"] == "storage" and item["severity"] == "CRITICAL"
    assert item["trading_blocked"] is True and "sterlingctl safe on" in item["next_action"]
    # The Snapback outbox owns Telegram for this alert: the router only observes it.
    assert nr._row_to_notification(_row(item["id"])).delegated == ("telegram",)
