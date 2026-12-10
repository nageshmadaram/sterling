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
