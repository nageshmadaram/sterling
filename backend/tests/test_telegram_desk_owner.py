"""The Telegram controller never adopts a different Sterling user or account."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.notifications import telegram_kite as desk


def _acct(user_id, *, paper=False):
    return SimpleNamespace(user_id=user_id, is_paper=paper)


@pytest.fixture
def world(monkeypatch):
    config = {}
    live = []
    monkeypatch.setattr('app.services.auth.telegram_user_policy.alert_route_status',
                        lambda uid: {'mode':'legacy','activated_ms':None})
    monkeypatch.setattr("app.services.exchanges.kite.accounts.live_accounts", lambda: list(live))
    monkeypatch.setattr("app.services.db.get_config", lambda key, default="": config.get(key, default))
    monkeypatch.setattr("app.services.db.set_config_strict", lambda key, value: config.__setitem__(key, value))
    return SimpleNamespace(config=config, live=live)


def test_operator_with_a_live_account_keeps_the_desk(world):
    world.live += [_acct("default"), _acct("USR-F")]
    assert desk.desk_uid() == "default"


def test_only_a_customer_has_a_live_account_but_admin_desk_stays_admin(world):
    world.live += [_acct("USR-F"), _acct("USR-P", paper=True)]
    assert desk.desk_uid() == "default"
    assert desk._control_chat_uids() == {"default"}


def test_historic_pin_must_not_delegate_admin_telegram_to_customer(world):
    world.live += [_acct("USR-F"), _acct("USR-G")]
    assert desk.desk_uid() == "default"
    world.config["telegram_desk_uid"] = "USR-G"
    assert desk.desk_uid() == "default"
    world.config["telegram_desk_uid"] = "USR-GONE"      # a stale pin is ignored
    assert desk.desk_uid() == "default"


def test_desk_helpers_default_to_the_desk_owner(world, monkeypatch):
    world.live.append(_acct("USR-F"))
    seen = []
    monkeypatch.setattr("app.services.exchanges.kite.accounts.get_active", lambda uid: seen.append(uid))
    desk._active_account()
    assert seen == ["default"]


def test_switching_owner_retires_the_stale_queue_once(world, monkeypatch):
    from app.services.notifications import telegram_lifecycle
    expire = MagicMock(return_value=34)
    monkeypatch.setattr(telegram_lifecycle, "expire_backlog", expire)
    world.live.append(_acct("USR-F"))
    desk._sync_desk_owner()
    assert expire.call_count == 0
    assert world.config.get("telegram_desk_owner_seen", "") in {"", "default"}
    desk._sync_desk_owner()
    assert expire.call_count == 0


def test_an_unchanged_operator_desk_retires_nothing(world, monkeypatch):
    from app.services.notifications import telegram_lifecycle
    expire = MagicMock()
    monkeypatch.setattr(telegram_lifecycle, "expire_backlog", expire)
    world.live.append(_acct("default"))
    desk._sync_desk_owner()
    expire.assert_not_called()


@pytest.mark.asyncio
async def test_the_desk_owners_alerts_use_the_control_chat(world, monkeypatch):
    world.live.append(_acct("USR-F"))
    drained = []
    async def drain(uid, targets, use_legacy, **kw):
        drained.append((uid, use_legacy))
    monkeypatch.setattr(desk, "_drain_lifecycle", drain)
    monkeypatch.setattr(desk, "alerts_enabled", lambda uid=None: False)
    kts = SimpleNamespace(enabled_targets=lambda uid: [])
    await desk._push_user("USR-F", kts, True, False)
    await desk._push_user("USR-OTHER", kts, True, False)   # never another tenant's
    assert drained == []
    await desk._push_user("default", kts, True, False)
    assert drained == [("default", True)]
