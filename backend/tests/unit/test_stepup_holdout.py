from datetime import datetime,date,timedelta
import pytest
from scripts.evaluate_stepup_holdout import freeze,evaluate,closed_net,metrics,validate


def protocol():
    return freeze([(date(2026,12,11)+timedelta(days=i)).isoformat() for i in range(20)],
                  "a"*40,datetime.fromisoformat("2026-12-10T12:00:00+05:30"))


def test_missing_days_not_dropped():
    result=evaluate(protocol(),{})
    assert len(result["issues"])==20
    assert result["fixed_sample_metrics"] is None
    assert result["promotion_eligible"] is False


def test_protocol_tampering_rejected():
    p=protocol()
    p["protocol"]["capital"]=100000
    with pytest.raises(ValueError,match="modified protocol"):
        validate(p)


def test_zero_trade_session_counted_as_zero_not_excluded():
    assert closed_net({"unresolved_positions":0,"complete_net_pnl":None,
                       "closed_trades":0,"net_closed_pnl":0})==0
    with pytest.raises(ValueError):
        closed_net({"unresolved_positions":1,"complete_net_pnl":None,
                    "closed_trades":0,"net_closed_pnl":0})


def test_descriptive_daily_statistics_keep_ties():
    m=metrics([{"next":10,"php":0,"delta":10},{"next":0,"php":0,"delta":0},
               {"next":-5,"php":0,"delta":-5}])
    assert m["sessions"]==3 and m["tie_days"]==1 and m["net_delta"]==5
    assert m["next_session_close_drawdown"]==5
