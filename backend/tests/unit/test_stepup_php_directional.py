from decimal import Decimal as D
from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from app.engines.stepup import StepUpLadderEngine, compute_level, STEPUP_UNIVERSE_42
from app.engines.stepup import php_directional as p
from app.services import stepup_signals as svc, stepup_tape

@pytest.mark.parametrize("profile", ["extended_v4", "geometry_dec14", "compound_110_023"])
def test_directional_profile_has_monotone_rungs_and_reversible_indices(profile):
    model=p.create_php_engine(profile)
    for kind in ("stock","index"):
        prices=[model._level(D("26000"),k,kind) for k in range(-8,9)]
        assert all(b>a>0 for a,b in zip(prices,prices[1:]))
    for symbol,opening in (("NIFTY",D("25989.15")),("BANKNIFTY",D("64640.45")),("SENSEX",D("84916.24"))):
        model.seed_from_open_bar(symbol=symbol,session_date="2026-12-14",session_open=opening,bar0_close=opening-D("1"),ts="09:16:00")
        boundary=model._level(opening,-4,"index")
        state,_,_=model.on_tick(symbol=symbol,session_date="2026-12-14",session_open=opening,ltp=boundary,ts="10:00:00")
        assert state.active and state.direction=="SELL" and state.entry_index==-4
        state,_,_=model.on_tick(symbol=symbol,session_date="2026-12-14",session_open=opening,ltp=state.initial_stop,ts="10:01:00")
        assert state.active and state.direction=="BUY"
        original=(state.direction,state.entry_index,state.signal_time,state.last_ts)
        new,events,meta=model.on_tick(symbol=symbol,session_date="2026-12-14",session_open=opening,ltp=boundary-D("100"),ts="16:20:29")
        assert (new.direction,new.entry_index,new.signal_time,new.last_ts)==original
        assert not events and meta.get("outside_regular_session") is True

def test_geometry_examples_and_baseline_isolation():
    model=p.create_php_engine("geometry_dec14")
    assert model._level(D("4090"),1,"stock")==D("4135")
    assert model._level(D("801.2"),-1,"stock")==D("792")
    assert model._level(D("64640.45"),-4,"index")==D("64035")
    assert model._level(D("84916.24"),-3,"index")==D("84323")
    assert compute_level(D("4090"),1,"stock")==D("4128")
    assert StepUpLadderEngine()._level(D("4090"),1,"stock")==D("4128")
    assert len(STEPUP_UNIVERSE_42)==42

def test_runtime_and_replay_factory_same_profile(monkeypatch):
    monkeypatch.setattr(p,"DEFAULT_PROFILE","geometry_dec14")
    runner=svc.SessionRunner("test","test",1,"2026-12-14")
    assert runner.engine._level(D("4090"),1,"stock")==D("4135")
    bars=[["2026-12-14T09:15:00+05:30",4090,4092,4089,4091,10],
          ["2026-12-14T09:16:00+05:30",4091,4096,4090,4095,10]]
    quote={"ohlc":{"open":4090,"high":4096,"low":4089,"close":4085},"last_price":4095}
    assert svc._replay_symbol_hybrid(runner,"BSE",bars,stepup_tape.LoadedSessionTape({},[],0),quote,datetime(2026,12,14,9,17,tzinfo=ZoneInfo("Asia/Kolkata")))
    state=runner.engine.get_state("BSE")
    assert state.active and state.target_price==D("4135")


def test_refinement_policy_is_global_and_equality_only():
    name="dec14_refine_central_s0_t0_o1"
    model=p.create_php_engine(name)
    d="2026-12-14"
    def tick(px,clock):
        return model.on_tick(symbol="BSE",session_date=d,session_open="4090",ltp=px,ts=clock)
    st=model.seed_from_open_bar(symbol="BSE",session_date=d,session_open="4090",bar0_close="4090",ts="09:16:00")
    assert st.direction=="SELL"
    stop=st.initial_stop
    st,events,_=tick(stop,"09:17:00")
    assert st.direction=="SELL" and not events
    st,events,_=tick(stop+D(".05"),"09:17:01")
    assert st.direction=="BUY" and events[0].kind=="stop_reversal"
    target=st.target_price
    st,events,_=tick(target,"09:18:00")
    assert st.entry_index==0 and not events
    st,events,_=tick(target+D(".05"),"09:18:01")
    assert st.entry_index==1 and events[0].kind=="target_advance"
    before=(st.direction,st.entry_index,st.last_ts)
    st,events,meta=tick("4000","16:20:29")
    assert (st.direction,st.entry_index,st.last_ts)==before and not events and meta["outside_regular_session"]


def test_refinement_all_profiles_are_ordered_and_isolated():
    historical = [name for name in p.REFINEMENT_POLICIES if name.startswith("dec14_refine_")]
    assert len(historical)==23
    for name in historical:
        eng=p.create_php_engine(name)
        for kind in ("stock","index"):
            prices=[eng._level(D("26000"),k,kind) for k in range(-8,9)]
            assert all(b>a>0 for a,b in zip(prices,prices[1:]))
        assert eng._level(D("64640.45"),-4,"index")==D("64035")
    assert p.create_php_engine("geometry_dec14").inclusive_stop
    assert compute_level(D("4090"),1,"stock")==D("4128")


def test_php_stop_band_uses_observed_reversal_price():
    # Retained EOD reference: reversal2007.6, low1=2000, target2022, BUY stop1992.
    # An entry-based seven-point stop incorrectly reverses at1992.5,
    # changing the final direction and subsequent target/rung transitions.
    model=p.create_php_engine()
    model.seed_from_open_bar(symbol="BHARTIARTL",session_date="2026-12-14",
                            session_open=2022,bar0_close=2021,ts="09:16:00")
    def tick(px,clock):
        return model.on_tick(symbol="BHARTIARTL",session_date="2026-12-14",
                             session_open=2022,ltp=px,ts=clock)
    st,_,_=tick(1999,"09:17:00")
    assert st.entry_index==-1 and st.direction=="SELL" and st.initial_stop==D("2007")
    st,_,_=tick(2007.6,"09:18:00")
    assert st.entry_index==-1 and st.direction=="BUY" and st.initial_stop==D("1992")
    st,ev,_=tick(1992.5,"15:29:58")
    assert not ev and st.direction=="BUY" and st.entry_price==D("2000") and st.target_price==D("2022")
    st,ev,_=tick(1991.5,"15:29:59")
    assert ev[0].kind=="stop_reversal" and st.direction=="SELL" and st.initial_stop==D("2007")
    # The legacy/shared engine keeps its entry-band behavior.
    legacy=StepUpLadderEngine()
    assert not legacy.stop_band_from_trigger

@pytest.mark.parametrize("trigger,expected", [(799.9,4),(800.1,5),(899.9,5),(900.1,6),(1999.9,7),(2000.1,8)])
def test_php_stop_band_is_symmetric_at_observed_trigger(trigger,expected):
    m=p.create_php_engine()
    for side in ("BUY","SELL"):
        st=m._build_state("BHARTIARTL","stock","2026-12-14",D("2022"),side,-1,
                          "15:30:00",None,"15:30:00",None,None,trigger_price=D(str(trigger)))
        assert abs(st.entry_price-st.initial_stop)==D(expected)


def test_retained_eod_reference_entry_target_and_stop_geometry():
    import json
    from pathlib import Path
    from app.engines.stepup import parse_level_index,resolve_instrument_type
    fixture=json.loads((Path(__file__).parents[1]/"fixtures/stepup_php_eod_geometry_20261214.json").read_text())
    m=p.create_php_engine()
    for row in fixture["rows"]:
        st=m._build_state(row["symbol"],resolve_instrument_type(row["symbol"]),"2026-12-14",
                          D(row["opening"]),row["direction"],parse_level_index(row["entry_level"]),
                          "15:30:00",None,"15:30:00",None,None,trigger_price=D(row["transition_price"]))
        assert (st.entry_price,st.target_price,st.initial_stop)==tuple(D(row[k]) for k in ("entry","target","stop")), row["symbol"]


def test_dec17_research_geometry_is_opt_in_and_preserves_policy():
    name = "compound_088_022_research"
    assert p.DEFAULT_PROFILE == "dec14_refine_central_s0_t1_o0"
    control = p.create_php_engine()
    candidate = p.create_php_engine(name)
    assert p.REFINEMENT_POLICIES[name] == p.REFINEMENT_POLICIES[p.DEFAULT_PROFILE]
    assert candidate._level(D("922.2"), 2, "stock") == D("939")
    assert candidate._level(D("2994"), -2, "stock") == D("2942")
    assert candidate._level(D("83407.57"), 2, "index") == D("83775")
    assert candidate._level(D("83407.57"), -1, "index") == D("83224")
    for kind in ("stock", "index"):
        prices = [candidate._level(D("26000"), k, kind) for k in range(-8, 9)]
        assert all(b > a > 0 for a, b in zip(prices, prices[1:]))
    for engine in (control, candidate):
        engine.seed_from_open_bar(symbol="RELIANCE", session_date="2026-12-17",
                                  session_open="1000", bar0_close="1001", ts="09:16:00")
        engine.on_tick(symbol="RELIANCE", ltp="1009", session_open="1000",
                       session_date="2026-12-17", ts="09:16:01")
    assert control.get_state("RELIANCE").entry_index == 0
    assert candidate.get_state("RELIANCE").entry_index == 1


def test_dec17_third_rung_research_only_changes_stock_rungs():
    prior = "compound_088_022_research"
    name = "compound_088_022_stock_third_0935_research"
    assert p.DEFAULT_PROFILE == "dec14_refine_central_s0_t1_o0"
    assert p.PROFILES[prior]["index"] == p.PROFILES[name]["index"]
    assert {r for r in p.PROFILES[prior]["stock"]
            if p.PROFILES[prior]["stock"][r] != p.PROFILES[name]["stock"][r]} == {-3, 3}
    assert p.REFINEMENT_POLICIES[name] == p.REFINEMENT_POLICIES[prior]
    candidate = p.create_php_engine(name)
    for opening, rung, expected in (
        ("3961", 3, "4073"), ("4037", -3, "3925"),
        ("2994", -3, "2911"), ("1059", 3, "1089"),
        ("2241", 3, "2304"), ("1235", -3, "1201"),
        ("1131", -3, "1100"),
    ):
        assert candidate._level(D(opening), rung, "stock") == D(expected)
    for kind in ("stock", "index"):
        prices = [candidate._level(D("26000"), k, kind) for k in range(-8, 9)]
        assert all(b > a > 0 for a, b in zip(prices, prices[1:]))
