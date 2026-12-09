from scripts.analyze_stepup_php_evidence import geometry, reversal_snapshot, observed_reversal, paired_report, header_report


def row(side="BUY", entry=1000, stop=994, target=1009, trigger="1006", label="10:00:00"):
    old = "sell" if side == "BUY" else "buy"
    level = "high1" if side == "BUY" else "low1"
    return dict(symbol="INFY", direction=side, entry=entry, stoploss=stop, exit=target, signal_time=label,
        raw_cells=["INFY", "1001", side, f"{entry}(open)", f"{target}({level})", str(stop),
                   "O:1000 H:1010 L:990", f"{old}/stoploss at{trigger}"])


def test_geometry_and_equality():
    assert all(geometry(row()).values())
    result = reversal_snapshot(row())
    assert result["consistent"] and result["equality"]


def test_snapshot_assumption_is_not_previous_state():
    current = row(trigger="1005.2")
    assert not reversal_snapshot(current)["consistent"]
    previous = row(side="SELL", stop=1005, target=991, trigger="994")
    result = observed_reversal(previous, current)
    assert result["classification"] == "OBSERVED_SAME_RUNG_CONSISTENT"
    assert result["previous_displayed_stop"] == 1005


def frame(stamp, value, complete=True):
    return {"source": {"complete": complete, "response_received": "2026-12-10T" + stamp + "+05:30",
                       "rows": {"INFY": value}}}


def test_paired_requires_baseline_and_never_bridges_missing_frames():
    before = row(side="SELL", stop=1006, target=991, trigger="994", label="09:16:00")
    after = row(label="09:16:10")
    baseline = row(label="15:20:00")
    frames = [frame("09:14:59", baseline), frame("09:16:01", before), frame("09:16:11", after)]
    result = paired_report(frames, "2026-12-10")
    assert result["counts"]["OBSERVED_SAME_RUNG_CONSISTENT"] == 1
    assert not paired_report(frames[1:], "2026-12-10")["observed_reversals"]
    frames.insert(2, frame("09:16:05", before, False))
    assert not paired_report(frames, "2026-12-10")["observed_reversals"]


def test_header_clock_conversion():
    result = header_report("date: Wed, 09 Dec 2026 23:09:20 GMT\n", ["04:39:20", "04:39:21"])
    assert result["page_clock_matches_http_date"] == [True, False]
