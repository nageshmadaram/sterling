from dataclasses import replace
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from app.engines.vector import Candidate,Fact,Play,Regime
from app.engines.vector.lifecycle import Expansion
from app.engines.vector.option_reference import ContractQuote,Policy as OptionPolicy
from app.engines.vector.position_management import Evidence,Policy as ManagementPolicy
from app.engines.vector.replay import Admission,Management,Frame,replay
from app.engines.vector.scanner import ScanPolicy,Spot

T=datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
SCAN=ScanPolicy("fixture",10,2,5,2)
MANAGE=ManagementPolicy("fixture",0.5,5)

def candidate():
    keys=("causal_data","regime_confirmed","active_universe","location_valid",
          "context_valid","nature_valid","trigger_confirmed","structural_stop",
          "room_for_trade","not_chasing","prior_base","fresh_expansion","orb_context")
    return Candidate("FIXTURE","STOCK",Play.ORB,T,Regime.BULL,
                     {k:Fact(True,T,"synthetic fixture") for k in keys},
                     100,99,opening_range_minutes=3)

def quote(at,bid=10,ask=10.1,expiry=date(2026,12,31),token=2):
    return ContractQuote(token,"FIXTURE",f"FIXTURE-{token}-CE","CE",100,
                         expiry,25,bid,ask,100,100,at,at)

def admission():
    return Admission(candidate(),"episode",T,OptionPolicy("fixture",5,5,1000,5,T.date(),1))

def start():
    return Frame(T,(Spot("FIXTURE",1,101,T,T),),(quote(T),),(admission(),))

def finish(with_book=True):
    at=T+M
    e=Evidence(at,500,500,True,999,False,False,Expansion.UNKNOWN,
               False,True,1,None,False,False)
    return Frame(at,(Spot("FIXTURE",1,102,at,at),),
                 (quote(at,12,12.1),) if with_book else (),
                 management=(Management("episode",e),))

def run(frames):
    return replay(frames,SCAN,MANAGE,fee_per_leg=1,slippage_per_unit=0.1,
                  max_quote_age_seconds=5)

def test_reference_replay_uses_actual_book_not_discretionary_evidence_prices():
    r=run((start(),finish()))
    assert r.entries==1 and not r.open_signals and r.unresolved_closed==0
    assert [x.action for x in r.legs]==["BUY_CE","SELL_TO_CLOSE"]
    assert abs(r.modeled_net_pnl-40.5)<1e-8

def test_missing_exit_and_open_path_are_not_zero_pnl():
    r=run((start(),finish(False)))
    assert r.entries==1 and r.unresolved_closed==1 and r.modeled_net_pnl is None
    assert r.legs[-1].price is None
    r=run((start(),))
    assert r.open_signals and r.modeled_net_pnl is None

def test_expiry_filter_keeps_valid_later_contract():
    f=start()
    # Both contracts qualify by spread/strike; nearest expiry would otherwise
    # win, then fail settlement policy instead of selecting the later one.
    f=replace(f,quotes=(quote(T,expiry=T.date(),token=3),quote(T)))
    r=run((f,))
    assert r.entries==1

def test_future_market_observations_are_rejected():
    import pytest
    f=replace(start(),quotes=(quote(T+M),))
    with pytest.raises(ValueError,match="future"):
        run((f,))

def test_duplicate_frame_is_rejected():
    import pytest
    with pytest.raises(ValueError,match="chronological"):
        run((start(),start()))
