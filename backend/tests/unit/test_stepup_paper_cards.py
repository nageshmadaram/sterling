import pytest
from scripts.stepup_paper_cards import project,PRIMARY


def test_card_keeps_underlying_levels_separate_from_option_prices():
    c={"symbol":"INFY","key":"NFO:INFYCE","side":"CE","strike":1000,"expiry":"2026-12-29","lot_size":100}
    e={"kind":"PAPER_OPEN","policy":PRIMARY,"day":"2026-12-10","live_execution":False,
       "receipt_ms":1796877000000,"signal_id":["INFY",1],"contract":c,
       "premium":70,"buy_fee":25,"underlying":1000,"underlying_stop":990,
       "underlying_target":1020,"premium_risk_inr":350}
    u={**e,"kind":"PAPER_UNRESOLVED","receipt_ms":e["receipt_ms"]+1000,"reason":"no_observed_exit"}
    r=project([e,u],e["day"])
    a=r["cards"][0]
    assert a["underlying_target"]==1020 and a["option_target"] is None
    assert a["status"]=="PAPER_UNRESOLVED" and a["actionable"] is False
    with pytest.raises(ValueError,match="unfinished"):
        project([e],e["day"])
