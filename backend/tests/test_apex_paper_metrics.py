"""Journal-backed paper economics; no broker or production database."""
import json
import sqlite3
from decimal import Decimal

from app.engines.apex.journal import Journal


def test_paper_metrics_preserve_settlement_order_and_unknown_outcomes():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE events (run TEXT, payload TEXT)")
        def event(kind, token, **data):
            db.execute("INSERT INTO events VALUES (?,?)", (
                "run", json.dumps(dict(kind=kind, token=token,
                                      signal_sequence=token, **data))))
        for token in (1, 2, 3, 4):
            event("PAPER_SIGNAL", token, lot_size=1000)
        # Settlement order differs from emission order.
        event("PAPER_RESULT", 2, status="CLOSED", gross_points="1", net_inr="900",
              observed_bid_excursion={"version":1,"samples":3,"mae_points":"0.2","mfe_points":"1.3"})
        event("PAPER_RESULT", 1, status="CLOSED", gross_points="-0.5", net_inr="-600")
        event("PAPER_RESULT", 3, status="NO_FILL", reason="entry_expired")
        result = Journal._economic_evidence(db, "run", {"settings":{"session_date":"2026-12-03"}})
    assert result["closed"] == 2
    assert result["unresolved"] == 1
    assert result["no_fill"] == 1
    assert Decimal(result["gross_observed_inr"]) == 500
    assert Decimal(result["modeled_charges_inr"]) == 200
    assert Decimal(result["net_observed_inr"]) == 300
    assert Decimal(result["realized_drawdown_inr"]) == 600
    assert Decimal(result["closed_win_rate"]) == Decimal("0.5")
    assert Decimal(result["mean_closed_net_inr"]) == 150
    assert result["observed_net_per_signal_inr"] is None
    assert result["excursion_sample_count"] == 1
    assert Decimal(result["mean_observed_mae_points"]) == Decimal("0.2")
    assert Decimal(result["mean_observed_mfe_points"]) == Decimal("1.3")
    assert result["economic_coverage"] == "PARTIAL"
    assert result["live_eligible"] is False


def test_no_closed_economics_is_unknown_not_a_zero_return():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE events (run TEXT, payload TEXT)")
        result = Journal._economic_evidence(db, "run", {"settings":{"session_date":"2026-12-03"}})
    for key in ("gross_observed_inr","modeled_charges_inr","realized_drawdown_inr",
                "closed_win_rate","mean_closed_net_inr"):
        assert result[key] is None
