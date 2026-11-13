"""AA0595 diagnostic queries only its target Kite client; never customer VWR597."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import external_positions as ep
from app.services.exchanges.kite import accounts as kite_accounts


class _Client:
    def __init__(self, account):
        self._account_id = account

    async def get_positions_raw(self):
        return {"net": []}


def _mock_accounts(monkeypatch):
    both = [
        SimpleNamespace(id="sterling-aa", kite_user_id="AA0595", is_paper=False, is_active=True),
        SimpleNamespace(id="sterling-customer", kite_user_id="VWR597", is_paper=False, is_active=True),
    ]
    calls = []

    async def acquire(acct):
        calls.append(acct.id)
        if acct.id != "sterling-aa":
            raise AssertionError("customer broker must not be contacted")
        return _Client(acct.id)

    async def automation(*args, **kwargs):
        return (), ()

    monkeypatch.setattr(kite_accounts, "bootstrap", lambda: None)
    monkeypatch.setattr(kite_accounts, "all_accounts", lambda: both)
    monkeypatch.setattr(kite_accounts, "acquire_client", acquire)
    monkeypatch.setattr(ep, "_known_symbols", lambda account: set())
    monkeypatch.setattr(ep, "_known_broker_ids", lambda account: (set(), set()))
    monkeypatch.setattr(ep, "_broker_automation", automation)
    return calls


@pytest.mark.asyncio
async def test_aa0595_scoped_query_does_not_contact_customer(monkeypatch):
    calls = _mock_accounts(monkeypatch)
    result = await ep.external_exposure(account="sterling-aa")
    assert result.readable is True
    assert result.accounts == ("sterling-aa",)
    assert calls == ["sterling-aa"]
    assert result.automation == ()


@pytest.mark.asyncio
async def test_absent_target_does_not_query_any_client(monkeypatch):
    calls = _mock_accounts(monkeypatch)
    result = await ep.external_exposure(account="unregistered-id")
    assert result.readable is False
    assert "not configured" in result.detail
    assert calls == []


def test_operator_command_is_explicit_and_non_deployment():
    from pathlib import Path
    script = Path(__file__).resolve().parents[3] / "scripts/sterlingctl"
    text = script.read_text()
    block = text.split("  exposure-account)", 1)[1].split("  egress)", 1)[0]
    assert 'external_exposure(account=account_id)' in block
    assert 'len(matches) != 1' in block
    assert 'if not result.readable' in block
    assert 'accounts.all_accounts()' in block
    assert 'maintenance-check' not in block
    assert 'set_active(' not in block
    assert 'save_session(' not in block
    assert 'record_observation(' not in block
