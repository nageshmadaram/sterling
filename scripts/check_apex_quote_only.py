#!/usr/bin/env python3
"""Isolated Apex quote-engine smoke checks; never imports a broker or live state."""
import os
import tempfile
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS

from app.engines.apex.live_signals import SignalEngine
from app.engines.apex.capture import Frame
from app.engines.apex.scanner import Contract, Snapshot
from app.services import apex_signal_history as store

DAY = date(2026, 11, 30)


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def engine(scope):
    c = Contract(123, "TEST26DEC100CE", "TEST", "NFO", "NFO-OPT", "CE",
                 date(2026, 12, 29), D("100"), D(".05"), 1000)
    return SignalEngine(NS(contracts=[c], stock_tokens={"TEST": 456}), DAY,
                        on_signal=lambda row: store.record(scope, DAY, row),
                        on_progress=lambda sid, p: store.record_progress(scope, DAY, sid, p))


def feed(e):
    for i in range(3):
        t = 1000000 + i * 1000
        spot = {"instrument_token": 456, "mode": "full", "tradable": True,
                "exchange_timestamp": t // 1000, "last_price": 100 + i * .05}
        opt = {"instrument_token": 123, "mode": "full", "tradable": True,
               "exchange_timestamp": t // 1000, "volume_traded": 1000 + i * 100,
               "depth": {"buy": [{"price": str(D("10") + D(".60") * i), "quantity": 1000}],
                         "sell": [{"price": str(D("10.05") + D(".60") * i), "quantity": 1000}]}}
        e.consume(Frame(2*i+1, t, Snapshot(spot, t, 2)), now_ms=t, connected=True, epoch=2)
        e.consume(Frame(2*i+2, t+1, Snapshot(opt, t+1, 2)), now_ms=t+1, connected=True, epoch=2)
    require(e.signals == 1 and len(e.active) == 1, "fixture must emit one signal")
    return t + 1


def expect_value_error(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("invalid ledger write was accepted")


def main():
    # Explicitly isolate all database writes, even when called from a deployed checkout.
    with tempfile.TemporaryDirectory(prefix="apex-smoke-") as d:
        os.environ["STERLING_STATE_ROOT"] = d
        for mode, reason in (("replay", "STREAM_SEQUENCE_REGRESSION"),
                             ("clock", "WALL_CLOCK_REGRESSION")):
            e = engine(mode)
            now = feed(e)
            if mode == "replay":
                replay = Frame(5, now+100, Snapshot({"instrument_token": 456, "mode": "full"}, now+100, 2))
                e.consume(replay, now_ms=now+100, connected=True, epoch=2)
                require(e.sequence == 6, "sequence high-water regressed")
            else:
                e.advance_clock(now)
                e.advance_clock(now-1)
            require(not e.active and not e.tracking, "invalid observations still active")
            rows, total = store.read(mode, DAY)
            require(total == 1 and rows[0]["outcome_state"] == "COVERAGE_INTERRUPTED"
                    and rows[0]["coverage_end_reason"] == reason, "terminal evidence missing")
            print("PASS", mode)
        require(store.read("different-account", DAY) == ([], 0), "cross-account disclosure")
        print("PASS isolation")
        scope = "monotonic-ledger"
        sid = store.record(scope, DAY, {"timestamp_ms": 1000, "last_quote_ms": 1000,
                                        "target_reached": 0, "outcome_state": "OBSERVING"})
        progress = {"last_quote_ms": 2000, "target_reached": 1, "outcome_state": "OBSERVING"}
        store.record_progress(scope, DAY, sid, progress)
        expect_value_error(lambda: store.record_progress(scope, DAY, sid, {**progress, "last_quote_ms": 1999}))
        expect_value_error(lambda: store.record_progress(scope, DAY, sid, {**progress, "target_reached": 0}))
        terminal = {**progress, "last_quote_ms": 3000, "outcome_state": "STOP_OBSERVED", "exit_reference": "11"}
        store.record_progress(scope, DAY, sid, terminal)
        store.record_progress(scope, DAY, sid, terminal)
        expect_value_error(lambda: store.record_progress(scope, DAY, sid, {**progress, "last_quote_ms": 4000}))
        print("PASS monotonic and terminal ledger")
        e = engine("checkpoint")
        now = feed(e)
        candidate = NS(depth=NS(worst_sell=D("11.20"), worst_buy=D("11.25")), contract=e.contracts[123])
        for delay in (1000, 2000, 3000):
            ts = now + delay
            e._observe_outcome(123, candidate, Frame(7+delay//1000, ts, Snapshot({"last_price": "11.20"}, ts, 2)), ts)
        rows, total = store.read("checkpoint", DAY)
        require(total == 1 and rows[0]["last_quote_ms"] == now+3000
                and rows[0]["target_reached"] == 0, "quiet quote checkpoint missing")
        e.reset()
        require(not e.last_persisted_quote, "checkpoint state leaked")
        print("PASS quiet quote checkpoint")
        e = engine("invalid-stock")
        now = feed(e)
        tick = {"instrument_token": 456, "mode": "full", "tradable": False,
                "exchange_timestamp": (now+100)//1000, "last_price": 100}
        e.consume(Frame(7, now+100, Snapshot(tick, now+100, 2)),
                  now_ms=now+100, connected=True, epoch=2)
        require(not e.snapshot(now+100, True)["signals"] and 123 in e.tracking,
                "bad stock reference must invalidate entry, not valid option observations")
        e._finish(123, "COVERAGE_INTERRUPTED", now-1, reason="TEST_CLOCK")
        rows, total = store.read("invalid-stock", DAY)
        require(total == 1 and rows[0]["outcome_at_ms"] == now,
                "terminal clock preceded last verified quote")
        print("PASS stock reference and terminal chronology")
    print("PASS 6 isolated smoke groups; synthetic quote fixtures only; no live broker or production DB")


if __name__ == "__main__":
    main()
