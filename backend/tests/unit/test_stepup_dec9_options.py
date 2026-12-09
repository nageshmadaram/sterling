from datetime import datetime, timedelta

import pytest

from scripts.compare_stepup_dec9_options import bars, metrics, replay, MODES


def test_exact_regular_session_grid_and_duplicate_rejection():
    start = datetime.fromisoformat("2026-12-09T09:15:00+05:30")
    rows = [[(start + timedelta(minutes=i)).isoformat(), 100, 102, 98, 101]
            for i in range(375)]
    assert len(bars(rows)) == 375
    with pytest.raises(ValueError, match="duplicate"):
        bars(rows + [rows[0]])
    with pytest.raises(ValueError, match="incomplete"):
        bars(rows[:-1])


def test_all_policies_share_cash_cost_and_long_only_invariant():
    # Synthetic unit-test fixture, not market performance evidence.
    prices = [1000.1, 1009.1, 1009.3, 1009.4, 1016.1, 1011.0] + [1010.0] * 369
    u = {"INFY": [(1000, 1001, 999, prices[0])] +
                 [(px, px, px, px) for px in prices[1:]]}
    contracts = {("INFY", kind): {"key": "NFO:INFYTEST"+kind, "symbol": "INFY",
                 "side": kind, "lot_size": 50} for kind in ("CE","PE")}
    options = {c["key"]: [(100, 101, 99, 100)] * 375 for c in contracts.values()}
    for mode in MODES:
        result = replay(mode, u, options, contracts, 20000, 10)
        assert result["unresolved_positions"] == 0
        for trade in result["ledger"]:
            assert trade["entry_action"] == "BUY " + trade["side"]
            assert trade["exit_action"] == "SELL_TO_CLOSE " + trade["side"]
            assert trade["entry_bar"] < trade["exit_bar"]
            assert trade["net"] < trade["gross"]
    assert replay("raw_close", u, options, contracts, 20000, 10)["trades"] > 0


def test_missing_data_is_not_zero_profit_proof():
    assert metrics([], False, {}, False)["complete_net_pnl"] is None
    assert metrics([], True, {}, True)["complete_net_pnl"] is None
