import pytest
from scripts.compare_stepup_paired_quote_results import audit_policy


def sample():
    return {"trades":[{"entry_receipt_ms":1,"exit_receipt_ms":2,"side":"CE",
        "entry_action":"BUY CE","exit_action":"SELL_TO_CLOSE CE","quantity":100,
        "buy_price_proxy":10,"sell_price_proxy":11,"gross":100,"fees":20,"net":80}],
        "closed_trades":1,"net_closed_pnl":80,"complete_net_pnl":80,"unresolved_positions":0}


def test_reconciliation():
    audit_policy(sample(),20000)
    p=sample()
    p["trades"][0]["net"]=81
    with pytest.raises(ValueError):
        audit_policy(p,20000)


def test_unresolved_not_complete():
    p=sample()
    p["unresolved_positions"]=1
    with pytest.raises(ValueError):
        audit_policy(p,20000)
