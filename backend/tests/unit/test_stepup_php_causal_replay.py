"""Dynamic PHP transition / causal replay regression tests; synthetic fixtures only."""
from datetime import datetime
from decimal import Decimal as D
from zoneinfo import ZoneInfo
from app.engines.stepup.php_directional import create_php_engine
from app.services import stepup_signals as svc, stepup_tape as tape

DAY="2026-12-14"
IST=ZoneInfo("Asia/Kolkata")

def at(hms):
    return datetime.fromisoformat(DAY+"T"+hms+"+05:30")

def observation(hms, price, receipt, identity):
    return tape.TapeTick(ts_s=int(at(hms).timestamp()),hms=hms,ltp=float(price),
        session_open=4090.,causal=True,source="ticker",
        received_ms=int(at(receipt).timestamp()*1000),observation_id=identity)

def bars():
    return [[DAY+"T09:15:00+05:30",4090,4093,4089,4091,100],
            [DAY+"T09:16:00+05:30",4091,4092,4070,4091,100]]

def replay(ticks, cutoff):
    runner=svc.SessionRunner("test","test",1,DAY)
    loaded=tape.LoadedSessionTape({"BSE":tape.SymbolTape(None,ticks)},[],len(ticks))
    ok=svc._replay_symbol_hybrid(runner,"BSE",bars(),loaded,{},at(cutoff))
    return ok,runner

def test_future_received_observation_cannot_reverse_earlier_state():
    late=observation("09:16:30",4070,"09:18:00","late")
    ok,runner=replay([late],"09:17:00")
    assert ok
    assert runner.engine.get_state("BSE").direction=="BUY"
    assert runner.recorded_ticks_used==0
    # A later reconstruction can include the same actual exchange observation.
    assert svc._php_replay_observations([late],at("09:18:00"))==[late]

def test_same_exchange_second_preserves_receipt_order_and_distinct_observations():
    first=observation("09:16:30",4070,"09:16:31","a")
    second=observation("09:16:30",4110,"09:16:32","b")
    assert svc._php_replay_observations([second,first,first],at("09:17:00"))==[first,second]
    ok,runner=replay([second,first,first],"09:17:00")
    assert ok and runner.recorded_ticks_used==2
    assert runner.engine.get_state("BSE").direction=="BUY"

def test_conflicting_observation_identity_fails_closed():
    a=observation("09:16:30",4070,"09:16:31","a")
    b=observation("09:16:30",4110,"09:16:31","a")
    ok,runner=replay([a,b],"09:17:00")
    assert not ok and runner.hydrate_error=="CONFLICTING_OBSERVATION_IDENTITY"
    assert runner.engine.get_state("BSE") is None

def test_ce_pe_reversal_sequence_and_target_advancement():
    model=create_php_engine()
    st=model.seed_from_open_bar(symbol="BSE",session_date=DAY,session_open=4090,bar0_close=4091,ts="09:16:00")
    assert st.direction=="BUY" and st.entry_index==0
    def tick(px,hms):
        return model.on_tick(symbol="BSE",session_date=DAY,session_open=4090,ltp=px,ts=hms)
    st,ev,_=tick(st.initial_stop-D("1"),"09:17:00")
    assert st.direction=="SELL" and [e.kind for e in ev]==["stop_reversal"]
    st,ev,_=tick(st.initial_stop+D("1"),"09:18:00")
    assert st.direction=="BUY" and [e.kind for e in ev]==["stop_reversal"]
    st,ev,_=tick(st.target_price+D("1"),"09:19:00")
    assert st.direction=="BUY" and st.entry_index==1 and [e.kind for e in ev]==["target_advance"]
    st,ev,_=tick(st.initial_stop-D("1"),"09:20:00")
    assert st.direction=="SELL" and st.entry_index==1 and [e.kind for e in ev]==["stop_reversal"]
    snapshot=(st.direction,st.entry_index,st.signal_time,st.last_ts)
    state,ev,_=tick(4200,"16:20:29")
    assert not ev and (state.direction,state.entry_index,state.signal_time,state.last_ts)==snapshot
