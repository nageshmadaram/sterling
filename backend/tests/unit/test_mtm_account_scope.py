import asyncio
from types import SimpleNamespace

import pytest

from app.services import live_safety as safety

NOW = 1800000000000


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(safety, "_OPEN_MTM", {})
    monkeypatch.setattr(safety, "time", SimpleNamespace(time=lambda: NOW / 1000))


class Broker:
    def __init__(self, account, mark=None, fail=False):
        self._account_id = account
        self.mark = mark
        self.fail = fail

    async def get_positions_raw(self, *, strict=False):
        assert strict
        if self.fail:
            raise RuntimeError("unavailable")
        return {"net": [{"quantity": 1, "unrealised": self.mark}]}


def test_two_accounts_keep_separate_marks():
    safety.record_open_mtm("u", -100, account_id="A")
    safety.record_open_mtm("u", 200, account_id="B")
    assert safety.open_mtm_inr("u", account_id="A") == -100
    assert safety.open_mtm_inr("u", account_id="B") == 200


def test_scoped_read_does_not_fall_back_to_uid():
    safety.record_open_mtm("u", 200)
    assert safety.open_mtm_inr("u", account_id="A") is None


def test_scoped_read_does_not_fall_back_to_other_user():
    safety.record_open_mtm("u", 200, account_id="A")
    assert safety.open_mtm_inr("v", account_id="A") is None


@pytest.mark.parametrize("account", ["", " A", 1, True])
def test_invalid_scope_refuses(account):
    with pytest.raises(ValueError):
        safety.record_open_mtm("u", -100, account_id=account)


def test_invalid_scoped_write_leaves_other_account_intact():
    safety.record_open_mtm("u", -100, account_id="A")
    safety.record_open_mtm("u", -200, account_id="B")
    with pytest.raises(ValueError):
        safety.record_open_mtm("u", float("nan"), account_id="A")
    assert safety.open_mtm_inr("u", account_id="A") is None
    assert safety.open_mtm_inr("u", account_id="B") == -200


def test_refresh_keeps_account_identity():
    asyncio.run(safety.refresh_open_mtm("u", Broker("A", -100)))
    asyncio.run(safety.refresh_open_mtm("u", Broker("B", 200)))
    assert safety.open_mtm_inr("u", account_id="A") == -100
    assert safety.open_mtm_inr("u", account_id="B") == 200
    assert safety.open_mtm_inr("u") == 200  # legacy compatibility only


def test_failed_refresh_preserves_other_scoped_account():
    asyncio.run(safety.refresh_open_mtm("u", Broker("A", -100)))
    asyncio.run(safety.refresh_open_mtm("u", Broker("B", -200)))
    with pytest.raises(RuntimeError):
        asyncio.run(safety.refresh_open_mtm("u", Broker("A", fail=True)))
    assert safety.open_mtm_inr("u", account_id="A") is None
    assert safety.open_mtm_inr("u", account_id="B") == -200


def test_scoped_freshness_independent_of_legacy_mark():
    safety.record_open_mtm("u", -100, account_id="A", ts_ms=NOW-300001)
    safety.record_open_mtm("u", 200)
    assert safety.open_mtm_inr("u", account_id="A") is None


def test_legacy_unscoped_read_preserved():
    safety.record_open_mtm("u", -100)
    assert safety.open_mtm_inr("u") == -100
