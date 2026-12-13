from datetime import date, datetime, timedelta
import pytest
from app.engines.gti_approx import IST
from app.engines.gti_approx_options import Contract, PremiumBar, select_itm, replay_premium

T=datetime(2026,12,10,10,0,tzinfo=IST)
def contract(strike, side="CE", expiry=date(2026,12,15), token=1):
    return Contract("NFO:TEST"+str(token),token,"NIFTY",expiry,strike,side,65)
def select(cs, **kw):
    args=dict(captured_at=T-timedelta(minutes=5),signal_at=T,spot=25000,
              side="CE",underlying="NIFTY",snapshot_complete=True)
    args.update(kw)
    return select_itm(cs,**args)
def candle(i,o=100,h=110,l=95,c=105):
    return PremiumBar(T+timedelta(minutes=i),o,h,l,c)
def simulate(bars,**kw):
    args=dict(signal_at=T,index_exit_confirmed_at=T+timedelta(minutes=2),
              as_of=T+timedelta(minutes=3),slippage_points=1,total_round_trip_fees=40)
    args.update(kw)
    return replay_premium(contract(24950),bars,**args)

def test_strict_itm_nearest_expiry_and_strike():
    cs=[contract(25000,token=1),contract(25050,token=2),contract(24900,token=3),
        contract(24950,token=4),contract(24990,expiry=date(2026,12,22),token=5)]
    assert select(cs).token==4
    assert select([contract(25050,"PE"),contract(24950,"PE",token=2)],side="PE").strike==25050

def test_future_or_incomplete_master_rejected():
    for kw in (dict(captured_at=T+timedelta(seconds=1)),dict(snapshot_complete=False)):
        with pytest.raises(ValueError,match="coverage"):
            select([contract(24950)],**kw)

def test_no_atm_fallback():
    with pytest.raises(ValueError,match="no eligible"):
        select([contract(25000)])

def test_premium_exit_uses_next_minute_open_and_costs():
    r=simulate([candle(0),candle(1),candle(2,120,125,115,122)])
    assert r["entry_premium"]==101 and r["exit_premium"]==119
    assert r["net_pnl"]==18*65-40 and not r["live_execution"]

def test_premium_stop_gap_and_slippage():
    r=simulate([candle(0),candle(1,60,65,55,62)])
    assert r["exit_reason"]=="PREMIUM_SL" and r["exit_premium"]==59
    assert r["net_pnl"]==(59-101)*65-40

def test_missing_minute_fails_closed():
    with pytest.raises(ValueError,match="missing premium minute"):
        simulate([candle(0),candle(2)])

def test_unconfirmed_and_stop_cap_rejected():
    with pytest.raises(ValueError,match="unconfirmed"):
        simulate([candle(0),candle(1),candle(2)],as_of=T+timedelta(minutes=2))
    with pytest.raises(ValueError,match="stop cap"):
        simulate([candle(0)],stop_points=36)
