"""Product-keyed read-only broker comparison; fixtures, no broker writes."""
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.services import strategy_broker_reconciliation as svc
from app.services.exchanges.kite import accounts
from app.services.simulation.identity import sim_uid,sim_account_id


def position(**changes):
    return dict(exchange="NFO",tradingsymbol="OPT",product="NRML",quantity=10,**{})|changes


def holding(**changes):
    return dict(symbol="OPT",status="EXCLUSIVE_RECORDED_LEDGER",
        exclusive_exchange="NFO",exclusive_product="NRML",
        recomputed_net_quantity=10,strategy_group="snapback")|changes


def report():
    return {"holdings":[holding()],"owner_scoped_reservations":{"recorded_held_capital_inr":"100"},
            "separate_or_unscoped_pnl_event_count":0}


@pytest.mark.parametrize("rows",[
    [position(quantity=True)],[position(quantity=0.5)],[position(quantity=float("inf"))],
    [position(product="CNC")],[position(),position()],[position(tradingsymbol="")],
])
def test_invalid_position_payload_does_not_become_flat(rows):
    with pytest.raises(ValueError):
        svc.derivative_positions({"net":rows})


def test_product_and_venue_are_not_pooled():
    observed,excluded=svc.derivative_positions({"net":[position(product="MIS"),position(exchange="BFO"),
        position(exchange="NSE",product="CNC")]})
    assert excluded==1
    result,unknown=svc.compare_derivatives(report(),observed)
    assert not unknown
    assert len(result)==3
    assert {r["status"] for r in result}=={"QUANTITY_MISMATCH","BROKER_POSITION_WITHOUT_EXCLUSIVE_LEDGER"}
    assert all(not r["strategy_ownership_verified"] for r in result)


def test_matching_quantities_never_certify_ownership_or_cash():
    result,unknown=svc.compare_derivatives(report(),{("NFO","OPT","NRML"):10})
    assert result[0]["status"]=="RECORDED_QUANTITY_MATCH_ONLY"
    assert not result[0]["strategy_ownership_verified"] and not unknown
    assert svc.margin_observation({"equity":{"net":0,"available":{"live_balance":-5}}})=={
        "equity_net_inr":"0","equity_live_balance_inr":"-5","equity_debits_inr":None}


def test_incomplete_local_history_remains_unallocated():
    result,unknown=svc.compare_derivatives({"holdings":[holding(status="UNALLOCATED")]},
                                          {("NFO","OPT","NRML"):10})
    assert unknown==["OPT"] and result[0]["status"]=="UNALLOCATED_LOCAL_HISTORY"


@pytest.fixture
def bound(monkeypatch):
    acct=SimpleNamespace(id="a",is_paper=False,token_is_live=True,kite_user_id="KITE1")
    client=SimpleNamespace(_is_paper=False,_account_id="a",_owner_user_id="alice",
        get_profile=AsyncMock(return_value={"user_id":"KITE1"}),
        get_positions_raw=AsyncMock(return_value={"net":[position()]}),
        get_margins=AsyncMock(return_value={"equity":{"net":1000}}))
    lookup=lambda uid,aid:acct if (uid,aid)==("alice","a") else None
    monkeypatch.setattr(accounts,"get",lookup)
    monkeypatch.setattr(accounts,"is_sim_account",lambda a:False)
    acquire=AsyncMock(return_value=client)
    monkeypatch.setattr(accounts,"acquire_client",acquire)
    monkeypatch.setattr(accounts,"client_is_current",lambda *args,**kwargs:True)
    monkeypatch.setattr(svc,"build_inventory_report",lambda *args:report())
    return client,acquire


@pytest.mark.asyncio
async def test_account_and_simulation_scope(bound):
    client,acquire=bound
    for uid,aid in [("bob","a"),("alice","foreign"),(sim_uid("alice"),sim_account_id("alice"))]:
        with pytest.raises(ValueError):
            await svc.inspect(uid,aid)
    acquire.assert_not_awaited()
    client.get_profile.assert_not_awaited()


@pytest.mark.asyncio
async def test_stable_read_exposes_observed_margin_without_free_capital(bound):
    client,_=bound
    result=await svc.inspect("alice","a")
    assert result["margin"]["equity_net_inr"]=="1000"
    assert result["broker_reconciled_free_capital_inr"] is None
    assert result["positions"][0]["status"]=="RECORDED_QUANTITY_MATCH_ONLY"
    assert not result["promotion_eligible"] and not result["strategy_ownership_verified"]
    assert client.get_positions_raw.await_count==2
    client.get_positions_raw.assert_awaited_with(strict=True)


@pytest.mark.asyncio
async def test_changed_position_read_refuses_snapshot(bound):
    client,_=bound
    client.get_positions_raw.side_effect=[{"net":[position()]},{"net":[position(quantity=20)]}]
    with pytest.raises(RuntimeError,match="CHANGED_DURING_READ"):
        await svc.inspect("alice","a")


@pytest.mark.asyncio
async def test_foreign_broker_profile_refuses_before_portfolio_read(bound):
    client,_=bound
    client.get_profile.return_value={"user_id":"OTHER"}
    with pytest.raises(PermissionError,match="PROFILE_IDENTITY_MISMATCH"):
        await svc.inspect("alice","a")
    client.get_positions_raw.assert_not_awaited()
    client.get_margins.assert_not_awaited()
