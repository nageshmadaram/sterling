from datetime import date,datetime,timedelta
import pytest
from app.engines.gti_approx import IST
from app.services import gti_approx_roll as roll, gti_approx_performance as perf

DAY=date(2026,12,14)
def future(expiry,token):
    return dict(exchange="NFO",segment="NFO-FUT",name="NIFTY",instrument_type="FUT",
                tradingsymbol=f"NIFTY{token}FUT",expiry=str(expiry),instrument_token=token)

def test_roll_includes_expiry_day_then_changes():
    next_day=DAY+timedelta(days=1)
    rows=[future(next_day,2),future(DAY,1)]
    assert roll.front(rows,DAY)["token"]==1
    assert roll.front(rows,next_day)["token"]==2

def test_roll_rejects_ambiguous_expiry():
    with pytest.raises(ValueError,match="ambiguous"):
        roll.front([future(DAY,1),future(DAY,2)],DAY)

def test_roll_full_day_counts_and_missing_bars():
    for i,n in [(3,125),(5,75)]:
        assert len(roll.slots(DAY,i))==n
    with pytest.raises(ValueError,match="incomplete"):
        roll.parse({"candles":[]},roll.slots(DAY,5),volume=True)

def test_metrics_include_cost_adjusted_loss_and_drawdown():
    trades=[dict(net_pnl=v,exit_reason="PREMIUM_SL" if v<0 else "INDEX_EXIT") for v in [100,-40,-80,60]]
    m=perf.metrics(trades)
    assert m["net_pnl"]==40 and m["closed_trade_drawdown"]==120
    assert m["profit_factor"]==pytest.approx(160/120)
    assert m["net_expectancy"]==10 and m["premium_stop_count"]==2
    assert perf.metrics([])["profit_factor"] is None

def test_missing_archive_not_counted_as_no_trade(monkeypatch):
    monkeypatch.setattr(perf.archive,"load",lambda *args:None)
    m=perf.report("scope",DAY,DAY,5,40,1,lambda _:True)
    assert m["missing_sessions"]==1 and m["complete_sessions"]==0
    assert not m["complete_range"] and m["by_volume_basis"]=={}


def test_performance_rejects_unknown_basis(monkeypatch):
    monkeypatch.setattr(perf.archive,"load",lambda *args:{"base":{"volume_basis":"unverified","session":{"signals":[]}}})
    monkeypatch.setattr(perf.research,"load",lambda *args:None)
    m=perf.report("scope",DAY,DAY,5,40,1,lambda _:True)
    assert m["missing_sessions"]==1
    assert m["by_volume_basis"]=={}

def test_performance_keeps_proxy_and_observed_separate(monkeypatch):
    proxy="single_listed_future_proxy_not_continuous"
    later=DAY+timedelta(days=1)
    def load(key,day,interval):
        return {"base":{"volume_basis":roll.BASIS if day==DAY else proxy,"session":{"signals":[{}]}}}
    monkeypatch.setattr(perf.archive,"load",load)
    monkeypatch.setattr(perf.research,"load",lambda *args:None)
    monkeypatch.setattr(perf.archive,"evaluate",lambda *args:{"complete_net_pnl":50,"rows":[{"result":{"net_pnl":50,"exit_reason":"INDEX_EXIT","entry_at":"10:00","exit_at":"10:05"}}]})
    m=perf.report("scope",DAY,later,5,40,1,lambda _:True)
    assert m["complete_sessions"]==2 and not m["complete_range"]
    assert m["by_volume_basis"][roll.BASIS]["net_pnl"]==50
    assert m["by_volume_basis"][proxy]["net_pnl"]==50

def test_performance_rejects_overlapping_trades(monkeypatch):
    monkeypatch.setattr(perf.archive,"load",lambda *args:{"base":{"volume_basis":roll.BASIS,"session":{"signals":[{},{}]}}})
    monkeypatch.setattr(perf.research,"load",lambda *args:None)
    trades=[{"net_pnl":10,"exit_reason":"INDEX_EXIT","entry_at":"10:00","exit_at":"10:05"},
            {"net_pnl":10,"exit_reason":"INDEX_EXIT","entry_at":"10:04","exit_at":"10:10"}]
    monkeypatch.setattr(perf.archive,"evaluate",lambda *args:{"complete_net_pnl":20,"rows":[{"result":t} for t in trades]})
    m=perf.report("scope",DAY,DAY,5,40,1,lambda _:True)
    assert m["missing_sessions"]==1 and m["by_volume_basis"]=={}

def test_metrics_reject_overflow():
    with pytest.raises(ValueError,match="nonfinite"):
        perf.metrics([{"net_pnl":1e308,"exit_reason":"INDEX_EXIT"}]*2)


def test_cost_sensitivity_keeps_identical_cohort(monkeypatch):
    def report(key,start,end,interval,fees,slippage,regular):
        changed=slippage>1.5
        return {"sessions":[{"date":str(DAY),"status":"UNAVAILABLE" if changed else "COMPLETE",
                             "volume_basis":roll.BASIS,"trade_count":1}],
                "expected_sessions":1,"complete_sessions":int(not changed),"missing_sessions":int(changed),
                "complete_range":not changed,"by_volume_basis":{roll.BASIS:{"net_pnl":50}}}
    monkeypatch.setattr(perf,"report",report)
    r=perf.sensitivity("scope",DAY,DAY,5,40,1,lambda _:True)
    assert len(r["scenarios"])==5
    assert r["scenarios"][0]["matched_base_cohort"]
    assert not r["scenarios"][2]["matched_base_cohort"]
    assert r["scenarios"][2]["by_volume_basis"]=={}
    assert not r["all_scenarios_comparable"]
