import asyncio
from types import SimpleNamespace
from app.core.auth import UserContext
from app.services import stepup_paper_history as h,stepup_signals


def test_cross_account_report_is_never_read(monkeypatch):
    monkeypatch.setattr(stepup_signals,"_connection_reason",lambda _: (SimpleNamespace(id="a"),None))
    def forbidden(*args):
        raise AssertionError("cross-account file read")
    monkeypatch.setattr(h,"load_report",forbidden)
    r=asyncio.run(h.get_history(UserContext(user_id="alice"),"2020-01-02","b"))
    assert r["reason"]=="ACCOUNT_CHANGED" and r["report"] is None


def test_switch_during_load_discards_report(monkeypatch):
    calls=iter([(SimpleNamespace(id="a"),None),(SimpleNamespace(id="b"),None)])
    monkeypatch.setattr(stepup_signals,"_connection_reason",lambda _:next(calls))
    monkeypatch.setattr(h,"load_report",lambda *args:{"account_scope":"private"})
    r=asyncio.run(h.get_history(UserContext(user_id="alice"),"2020-01-02","a"))
    assert r["reason"]=="ACCOUNT_CHANGED" and r["report"] is None


def valid_report():
    return {"schema":1,"session_date":"2026-12-10","account_scope":"a"*24,
            "policy":h.PRIMARY,"research_only":True,"live_execution":False,
            "actionable":False,"profitability_verified":False,
            "slippage_bps_per_side":25,"capture_issues":[],"source_commit":"b"*40,
            "cards":[{"symbol":"INFY","contract":"NFO:INFYCE","expiry":"2026-12-29",
                     "side":"CE","quantity":100,"strike":1000,"entry_premium_proxy":70,
                     "entry_fee":25,"underlying_entry":1000,"underlying_stop":990,
                     "underlying_target":1020,"modeled_premium_risk_inr":350,
                     "entry_at":"2026-12-10T10:00:00+05:30","status":"PAPER_UNRESOLVED",
                     "actual_fill":False,"actionable":False,"option_target":None,
                     "option_stop_price":None}]}


def test_report_never_claims_profitability_or_unresolved_realized_pnl():
    import pytest
    doc=valid_report()
    assert h.validate_report(doc,doc["session_date"],doc["account_scope"])==doc
    doc["profitability_verified"]=True
    with pytest.raises(ValueError,match="invalid paper artifact"):
        h.validate_report(doc,doc["session_date"],doc["account_scope"])
    doc["profitability_verified"]=False
    doc["cards"][0]["net_pnl"]=100
    with pytest.raises(ValueError,match="unresolved card"):
        h.validate_report(doc,doc["session_date"],doc["account_scope"])


def test_closed_paper_exit_cannot_precede_entry():
    import pytest
    doc=valid_report()
    doc["cards"][0].update(status="PAPER_CLOSED",exit_premium_proxy=71,
                           transaction_charges=50,net_pnl=50,
                           exit_at="2026-12-10T09:59:00+05:30")
    with pytest.raises(ValueError,match="exit chronology"):
        h.validate_report(doc,doc["session_date"],doc["account_scope"])
