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
