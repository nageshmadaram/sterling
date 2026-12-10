import pytest
from scripts.compare_stepup_unified_results import reconcile
from scripts.evaluate_stepup_standalone import fees
from scripts.stepup_next_portfolio import LANES


def opened(sym,slot,stamp,premium):
    c={"key":"NFO:"+sym+"CE","symbol":sym,"side":"CE","lot_size":100}
    return {"kind":"PAPER_OPEN","slot":slot,"contract":c,"signal_id":[sym,1],
            "receipt_ms":stamp,"live_execution":False,"premium":premium,
            "buy_fee":fees(c,"BUY",premium)}


def closed(o,stamp,sell):
    c=o["contract"]
    fee=fees(c,"SELL",sell)
    gross=(sell-o["premium"])*100
    t={"contract":c["key"],"symbol":c["symbol"],"side":"CE","quantity":100,
       "entry_action":"BUY CE","exit_action":"SELL_TO_CLOSE CE",
       "entry_receipt_ms":o["receipt_ms"],"exit_receipt_ms":stamp,
       "buy_price_proxy":o["premium"],"sell_price_proxy":sell,
       "gross":gross,"buy_fee":o["buy_fee"],"sell_fee":fee,
       "fees":o["buy_fee"]+fee,"net":gross-o["buy_fee"]-fee}
    return {**o,"kind":"PAPER_CLOSED","receipt_ms":stamp,"trade":t}


def result(events):
    t=[e["trade"] for e in events if e["kind"]=="PAPER_CLOSED"]
    net=round(sum(x["net"] for x in t),2)
    return {"trades":t,"closed_trades":len(t),"net_closed_pnl":net,
            "complete_net_pnl":net,"unresolved_positions":0,"audit":{}}


def test_portfolio_reconciles_overlapping_affordable_trades():
    a,b=opened("INFY",0,1,60),opened("TCS",1,2,60)
    events=[a,b,closed(a,3,62),closed(b,4,61)]
    assert reconcile(result(events),events,20000,LANES[0])["peak_positions"]==2


def test_portfolio_rejects_double_spending():
    a,b=opened("INFY",0,1,120),opened("TCS",1,2,120)
    events=[a,b,closed(a,3,122),closed(b,4,121)]
    with pytest.raises(ValueError,match="shared budget"):
        reconcile(result(events),events,20000,LANES[0])


def test_fee_tampering_rejected():
    a=opened("INFY",0,1,60)
    e=closed(a,3,62)
    e["trade"]["buy_fee"]+=1
    with pytest.raises(ValueError,match="trade fee"):
        reconcile(result([a,e]),[a,e],20000,"exhaustion_initial_quote_v1")


@pytest.mark.parametrize("metric",["profit_factor","closed_trade_drawdown","net_expectancy","win_rate"])
def test_reported_comparison_metric_tampering_rejected(metric):
    a,b=opened("INFY",0,1,60),opened("TCS",0,4,60)
    events=[a,closed(a,3,62),b,closed(b,5,58)]
    policy=result(events)
    policy[metric]=999999
    with pytest.raises(ValueError,match=f"reported {metric} mismatch"):
        reconcile(policy,events,20000,"exhaustion_initial_quote_v1")


def test_same_receipt_portfolio_exits_are_grouped_for_drawdown():
    a,b=opened("INFY",0,1,60),opened("TCS",1,2,60)
    events=[a,b,closed(a,3,62),closed(b,3,58)]
    policy=result(events)
    metrics=reconcile(policy,events,20000,LANES[0])
    assert metrics["closed_trade_drawdown"]==max(0,-policy["net_closed_pnl"])
    assert metrics["win_rate"]==.5
    assert metrics["total_closed_charges"]>0
    assert metrics["gross_closed_pnl"]==0


def test_unresolved_event_must_match_signal_identity():
    a=opened("INFY",0,1,60)
    unresolved={**a,"kind":"PAPER_UNRESOLVED","receipt_ms":2,"signal_id":["INFY",99]}
    policy={**result([a]),"complete_net_pnl":None,"unresolved_positions":1}
    with pytest.raises(ValueError,match="unresolved position mismatch"):
        reconcile(policy,[a,unresolved],20000,"exhaustion_initial_quote_v1")


@pytest.mark.parametrize("baseline,session,qualified", [
    (42,42,True), (42,1,False), (41,42,False), (0,0,False)
])
def test_php_comparison_requires_full_reference_universe(baseline,session,qualified):
    from scripts.compare_stepup_unified_results import complete_reference_coverage
    assert complete_reference_coverage({
        "premarket_baseline_symbols":baseline,
        "observed_session_symbols":session,
    }) is qualified
