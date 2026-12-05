from dataclasses import replace
from datetime import datetime
from fractions import Fraction
import pytest

from app.engines.pcr.execution_economics import (
    EconomicsError, book_fill, entry_cap, net_points,
)
from app.engines.pcr.scalp_research import Contract, Tick, Rules, discover, evaluate

T=int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)
CONTRACT=Contract("kite","a","NFO","AXISBANK","AXISBANK-TEST-CE",1,
                  "2026-11-26","call",1200,.05,"stock_option")
RULES=Rules(lots=1,round_trip_cost=120,target_points=1,loss_budget=20000,
            scenario_exit_price=13.5,max_spread_points=.5,max_source_lag_ms=1000,
            max_gap_ms=3000,min_entry_delay_ms=1000,max_entry_delay_ms=2000,
            min_bid_velocity=.5,min_bid_acceleration=.1,stop_points=1,
            max_hold_ms=3000,exit_mode="fixed_target",
            trail_activation_points=1,trail_distance_points=1,structure_exit=True)


def levels(price,qty=1200):
    return [{"price":price,"quantity":qty}]


def tick(i,bid,*,contract=CONTRACT,ask=None):
    t=T+i*1000
    ask=float(Fraction(str(bid))+Fraction(1,10)) if ask is None else ask
    spot=100+i if contract.side=="call" else 100-i
    return Tick(contract,"fixture-stream",i,t-50,t,spot,t-100,bid,ask,
                levels(bid),levels(ask),"stream")


def sample(contract=CONTRACT):
    return [tick(i,bid,contract=contract) for i,bid in enumerate([10,10.5,11.5,11.5,13.5])]


def run(ticks,rules=RULES):
    return evaluate(ticks,rules=rules,session_allowed=lambda t,e:True)


def decision(ticks,rules=RULES):
    return discover(ticks,rules=rules,session_allowed=lambda t,e:True)


def test_exact_depth_and_cap():
    buy=book_fill([{"price":10.05,"quantity":500},{"price":10.1,"quantity":700}],
                  1200,tick_size=.05,side="buy")
    assert buy["amount"]==Fraction(12095)
    assert buy["worst_price"]==Fraction("10.1")
    assert entry_cap(exit_scenario=13.53,target_points=1,round_trip_cost=120,
                     size=1200,tick_size=.05,loss_budget=20000)==Fraction("12.4")
    assert entry_cap(exit_scenario=13.53,target_points=1,round_trip_cost=120,
                     size=1200,tick_size=.05,loss_budget=120)==0
    assert net_points(debit=Fraction(12000),credit=Fraction(13320),
                      round_trip_cost=120,size=1200)==1


@pytest.mark.parametrize("book",[
    [{"price":10.01,"quantity":1200}],
    [{"price":10.1,"quantity":600},{"price":10.05,"quantity":600}],
    [{"price":10,"quantity":True}],
])
def test_malformed_depth_refused(book):
    with pytest.raises(EconomicsError):
        book_fill(book,1200,tick_size=.05,side="buy")
    assert book_fill(levels(10,1199),1200,tick_size=.05,side="buy") is None


def test_one_point_net_target_uses_later_executable_quotes():
    result=run(sample())
    assert result["decision"]["status"]=="candidate"
    assert result["decision"]["qualified"] is False
    assert result["decision"]["preferred_lot_size"] is True
    assert result["decision"]["entry_cap"]==12.4
    assert result["decision"]["pcr_context"] is None
    assert result["entry_ms"]==T+3000 and result["exit_ms"]==T+4000
    assert result["status"]=="completed"
    assert result["reason"]=="observed_net_target"
    assert result["net_points"]==1.8
    assert result["net_pnl"]==2160


def test_put_direction_and_small_lot_not_automatically_disqualified():
    c=replace(CONTRACT,side="put",lot_size=600)
    result=run(sample(c))
    assert result["decision"]["status"]=="candidate"
    assert result["decision"]["preferred_lot_size"] is False
    assert result["net_points"]==1.7


@pytest.mark.parametrize("mutation",[
    lambda t:replace(t,transport="rest"),
    lambda t:replace(t,contract=replace(CONTRACT,instrument_kind="index_option")),
    lambda t:replace(t,contract=replace(CONTRACT,expiry="2026-11-17")),
    lambda t:replace(t,receipt_ms=t.source_ms-1),
    lambda t:replace(t,source_ms=t.receipt_ms-1001),
    lambda t:replace(t,sequence=t.sequence+2),
    lambda t:replace(t,buy_depth=levels(t.bid,1199)),
    lambda t:replace(t,spot=100),
])
def test_missing_required_evidence_waits(mutation):
    frames=sample()
    frames[2]=mutation(frames[2])
    result=run(frames)
    assert result["decision"]["status"]=="wait"
    assert result["entry_ms"] is None and result["net_pnl"] is None


def test_future_data_never_alters_decision_and_missing_depth_censors():
    a=sample()
    b=a[:4]+[replace(a[4],buy_depth=levels(a[4].bid,10))]
    result=run(b)
    assert result["decision"]==run(a)["decision"]
    assert result["status"]=="incomplete" and result["net_pnl"] is None


def test_missed_entry_never_chases_above_cap():
    ticks=sample()[:3]+[tick(3,13),tick(4,13),tick(5,13)]
    result=run(ticks)
    assert result["status"]=="missed_entry"
    assert result["missed_entry_quotes"]==2
    assert result["entry_ms"] is None


def test_stop_gap_can_lose_more_than_stop_and_trail_not_guaranteed():
    ticks=sample()[:4]+[tick(4,8)]
    result=run(ticks)
    assert result["reason"]=="observed_stop"
    assert result["net_points"]==-3.7
    rules=replace(RULES,exit_mode="trailing")
    ticks=sample()[:4]+[tick(4,15),tick(5,12)]
    result=run(ticks,rules)
    assert result["reason"]=="observed_trailing_exit"
    assert result["net_points"]==.3
    assert result["mfe_points"]==3.3


def test_explicit_time_exit_and_terminal_mark_are_different():
    ticks=sample()[:4]+[tick(4,12)]
    result=run(ticks)
    assert result["status"]=="incomplete"
    assert result["last_mark_net_points"]==.3 and result["net_pnl"] is None
    result=run(ticks,replace(RULES,max_hold_ms=1000))
    assert result["reason"]=="observed_time_exit" and result["net_points"]==.3


def test_structure_failure_prevents_entry_or_exits_later():
    a=sample()
    result=run(a[:3]+[replace(a[3],spot=99),a[4]])
    assert result["status"]=="missed_entry"
    assert result["entry_ms"] is None
    frames=a[:4]+[replace(tick(4,12),spot=99)]
    result=run(frames)
    assert result["reason"]=="observed_structure_exit"
    assert result["net_points"]==.3
    assert run(frames,replace(RULES,structure_exit=False))["status"]=="incomplete"
