"""Synthetic geometry and index adaptation fixtures, not performance data."""
from dataclasses import replace
from datetime import datetime,timedelta,date
from zoneinfo import ZoneInfo
from app.engines.vector import Fact, Regime
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed,Series,GeometryPolicy,pivots,detect_base,breakout
from app.engines.vector.context import HistoricalEpisode,historical_nature,market_phase
from app.engines.vector.entry_features import opening_range,known_day_low,candle_avwap
from app.engines.vector.index_research import IndexCandidate,IndexProfile,evaluate_index,choose_index_reference
from app.engines.vector.option_reference import Policy,ContractQuote

START=datetime(2026,12,3,9,15,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
P=GeometryPolicy("fixture-v1",1,3,1,0.5,0.8,6,0.5,2)


def series(prices, interval=M):
    rows=tuple(Closed(Bar(START+i*interval,p,p+0.2,p-0.2,p,100-i),
                      START+(i+1)*interval) for i,p in enumerate(prices))
    return Series(rows,interval,rows[-1].known_at,tuple(r.bar.start for r in rows))


def base_and_break(direction="UP"):
    prices=(98,100,90,100.1,96,100.2,99.5)
    if direction=="DOWN":
        prices=tuple(200-x for x in prices)
    pre=series(prices)
    t=pre.as_of
    b=Bar(t,99.5,102.5,99.4,102,200)
    if direction=="DOWN":
        b=Bar(t,200-b.open,200-b.low,200-b.high,200-b.close,b.volume)
    return pre,breakout(pre,Closed(b,t+M),P,direction)


def test_pivots_confirm_only_after_right_bar():
    s=series((98,100,90))
    assert pivots(s,1)[0].confirmed_at==s.as_of
    assert not pivots(replace(s,as_of=s.as_of-M),1)
    assert not pivots(replace(s,expected_starts=s.expected_starts[:-1]),1)


def test_base_break_up_and_down_and_missing_history():
    for direction in ("UP","DOWN"):
        s,b=base_and_break(direction)
        base=detect_base(s,P,direction)
        assert base is not None and b is not None
        assert base.shape=="HORIZONTAL_CONTRACTION"
        assert b.direction==direction and b.known_at>s.as_of
        assert not detect_base(replace(s,expected_starts=()),P,direction)
    assert detect_base(series((98,100,90,100.1,85,100.2,99.5)),P) is None


def test_microbase_30s_and_opening_features():
    assert detect_base(series((98,100,90,100.1,96,100.2,99.5),M/2),P)
    s=series((100,101,99,102))
    r=opening_range(s,START,3)
    assert r and r.high==101.2 and r.low==98.8
    assert known_day_low(s,START)==98.8
    assert candle_avwap(s,START) is not None
    assert candle_avwap(replace(s,bars=tuple(replace(x,bar=replace(x.bar,volume=None)) for x in s.bars)),START) is None


def test_historical_nature_requires_resolved_repeated_episodes():
    e1=HistoricalEpisode(START,START+M,100,110,101,False,False,None)
    e2=replace(e1,breakout_at=START+2*M,resolved_at=START+3*M)
    assert historical_nature((e1,e2),START+4*M,min_episodes=2,min_continuation_pct=5).classification=="LINEAR"
    assert historical_nature((e1,e2),START+2*M,min_episodes=2,min_continuation_pct=5).classification=="UNKNOWN"
    assert historical_nature((e1,e1),START+4*M,min_episodes=2,min_continuation_pct=5).classification=="UNKNOWN"
    assert market_phase(series((98,100,90)),101,1,min_open_room_pct=5,
                        historical_coverage_verified=True,no_overhead_supply_verified=False).phase=="UNKNOWN"


def index_fixture(direction):
    _,b=base_and_break(direction)
    assert b is not None
    facts={k:Fact(True,b.known_at,"synthetic fixture") for k in
           ("index_identity_verified","causal_data","regime_confirmed",
            "index_structure_reviewed","room_for_trade","not_chasing",
            "fresh_expansion","calendar_verified")}
    c=IndexCandidate("FIXTURE_INDEX",b.known_at,Regime.BULL if direction=="UP" else Regime.BEAR,
                     "INDEX_VCP",b,facts)
    return c,IndexProfile("synthetic-v1",("INDEX_VCP",),True,5)


def test_index_research_buy_ce_and_pe_reference_only():
    for direction,side in (("UP","CE"),("DOWN","PE")):
        c,p=index_fixture(direction)
        d=evaluate_index(c,p)
        assert d.eligible and d.option_side==side and d.research_only
        q=ContractQuote(11,c.underlying,"FIXTURE-"+side,side,100,date(2026,12,31),
                        25,9.9,10,25,25,c.as_of,c.as_of)
        result=choose_index_reference(c,p,100,(q,),Policy("fixture",5,2,1000,5,c.as_of.date(),1))
        assert result and result.research_only and result.entry_reference==10
        assert not evaluate_index(replace(c,as_of=c.as_of+6*timedelta(seconds=1)),p).eligible
    c,p=index_fixture("DOWN")
    assert not evaluate_index(c,replace(p,allow_bearish_mirror=False)).eligible
