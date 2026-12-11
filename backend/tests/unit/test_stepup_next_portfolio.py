from types import SimpleNamespace
import pytest
from scripts.stepup_next_portfolio import PortfolioPolicy, LANES


def c(sym="INFY",side="CE"):
    return {"symbol":sym,"side":side,"lot_size":100,"key":"NFO:"+sym+side}


def portfolio(lane=LANES[0]):
    return PortfolioPolicy(lane,20000,25,lambda _:None)


def test_shared_budget_counts_open_cash_and_entry_fees():
    p=portfolio()
    a,b=p.slots
    a.position=SimpleNamespace(contract=c(),premium=150.,buy_cost=50.)
    assert p.free_cash(b)==4950
    assert p.admission(b,c("TCS"),4951,200)=="portfolio_cash_rejected"
    assert p.admission(b,c("TCS"),4950,200) is None
    assert p.admission(b,c("INFY","PE"),1000,50)=="portfolio_duplicate_underlying"


def test_reservation_and_closed_losses_reduce_other_slot_capacity():
    p=portfolio()
    a,b=p.slots
    a.pending=({},("INFY",1),c(),1)
    a.reserved=(8000.,400.)
    b.net=-1000.
    assert p.free_cash(b)==11000
    a.pending=None
    assert p.free_cash(b)==19000
    b.net=1000.
    assert p.budget()==20000


def test_risk_and_direction_are_separate_hypotheses():
    p=portfolio(LANES[1])
    a,b=p.slots
    assert p.admission(a,c(),8100,401)=="portfolio_per_trade_risk_rejected"
    a.pending=({},("INFY",1),c(),1)
    a.reserved=(8000.,400.)
    assert p.admission(b,c("TCS"),8000,400) is None
    q=portfolio(LANES[2])
    a,b=q.slots
    a.pending=({},("INFY",1),c(),1)
    a.reserved=(8000.,400.)
    assert q.admission(b,c("TCS"),8000,400)=="portfolio_direction_concentration_rejected"
    assert q.admission(b,c("TCS","PE"),8000,400) is None


def test_zero_trades_is_not_proof_of_profitability():
    p=portfolio()
    assert p.result()["complete_net_pnl"] is None
    assert p.slots[0].used is p.slots[1].used


def rows_and_contracts():
    rows={}
    contracts={}
    for token,sym in enumerate(("INFY","TCS"),1):
        rows[sym]={"symbol":sym,"data_eligible":True,"status":"WATCH",
                   "trigger_time":"09:59:30","transitions":1,"direction":"BUY",
                   "entry":100.,"ltp":103.,"stop":95.,"target":120.,
                   "reward_risk":2.125,"momentum_r":.5,"efficiency":.7}
        contracts[sym,"CE"]={**c(sym),"instrument_token":token}
    return rows,contracts


def quote_map(contracts,receipt,prices):
    return {v["key"]:{"instrument_token":v["instrument_token"],
                       "exchange_timestamp":receipt.isoformat(),
                       "bid":{"price":prices[v["symbol"]]-.05,"quantity":100},
                       "ask":{"price":prices[v["symbol"]],"quantity":100}}
            for v in contracts.values()}


def test_two_intents_share_cash_and_later_repricing_rejects_second_fill():
    from scripts.evaluate_stepup_standalone import clock
    rows,contracts=rows_and_contracts()
    p=portfolio()
    decision=clock("2026-12-10T10:00:00+05:30")
    started=clock("2026-12-10T10:00:02+05:30")
    receipt=clock("2026-12-10T10:00:03+05:30")
    p.decide(rows,contracts,decision,options=quote_map(
        contracts,decision,{"INFY":60,"TCS":60}))
    assert all(s.pending is not None for s in p.slots)
    assert p.slots[0].pending[2]["symbol"]=="INFY"
    assert p.slots[1].pending[2]["symbol"]=="TCS"
    p.receive(rows,rows,quote_map(contracts,receipt,{"INFY":60,"TCS":150}),
              started,receipt)
    assert p.slots[0].position is not None
    assert p.slots[1].position is None
    assert all(s.pending is None for s in p.slots)
    assert p.peak_cash<=p.capital
    assert p.result()["complete_net_pnl"] is None


def test_both_affordable_fills_use_one_budget():
    from scripts.evaluate_stepup_standalone import clock
    rows,contracts=rows_and_contracts()
    p=portfolio(LANES[1])
    decision=clock("2026-12-10T10:00:00+05:30")
    started=clock("2026-12-10T10:00:02+05:30")
    receipt=clock("2026-12-10T10:00:03+05:30")
    p.decide(rows,contracts,decision,options=quote_map(
        contracts,decision,{"INFY":60,"TCS":60}))
    p.receive(rows,rows,quote_map(contracts,receipt,{"INFY":60,"TCS":60}),
              started,receipt)
    assert p.peak_positions==2
    assert p.peak_cash<=p.capital
    assert p.peak_risk<=p.capital*.04
    assert p.result()["unresolved_positions"]==2
