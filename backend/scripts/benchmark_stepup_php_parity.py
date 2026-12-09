"""Read-only single-session StepUp benchmark; source labels never enter the engine."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from app.engines.stepup import STEPUP_UNIVERSE_42, project_row
from app.services import stepup_signals as service, stepup_tape
from app.services.exchanges.kite import accounts

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/stepup_php_20261209.json"


class NullTape:
    def record_tick(self, **kwargs: Any) -> None:
        pass


async def main(args: argparse.Namespace) -> None:
    fixture = json.loads(FIXTURE.read_text())
    day = fixture["session_date"]
    expected = {row[0]: row[1:] for row in fixture["rows"]}
    assert len(expected) == 42 and set(expected) == set(STEPUP_UNIVERSE_42)
    now = datetime.now(service.IST)
    assert now >= datetime.fromisoformat(day + "T15:30:00+05:30"), "Session not complete"
    accounts.bootstrap()
    eligible = [
        a for a in accounts.live_accounts()
        if a.is_active and not a.is_paper and a.access_token_enc
    ]
    assert len(eligible) == 1, "Exactly one active real Kite account required"
    account = eligible[0]
    client = await accounts.acquire_client(account)
    try:
        tokens = await service._resolve_tokens(client)
        quotes = await client.get_quote([service._quote_key(s) for s in expected])
        stepup_tape._TAPE_DIR_OVERRIDE = args.tape_root
        tape = stepup_tape.load_session_tape(day, account.user_id, str(account.id))
        runner = service.SessionRunner(account.user_id, str(account.id), 1, day)
        runner.tick_tape = NullTape()  # do not modify production or research tapes
        inputs, results = {}, []
        for sym in expected:
            direction, entry, target, stop, ltp, source_time = expected[sym]
            q = quotes.get(service._quote_key(sym), {}) if isinstance(quotes, dict) else {}
            q = {k: q[k] for k in ("last_price", "ohlc", "last_trade_time", "exchange_timestamp", "timestamp") if k in q}
            quote_clock = None
            try:
                quote_clock = service._extract_quote_timing(q, day, "")[0]
            except ValueError:
                pass
            # Wrong-session or different closing-price snapshots are not paired.
            same_snapshot = (
                quote_clock is not None
                and service._valid_price(q.get("last_price"))
                and abs(float(q["last_price"]) - ltp) < 0.00001
            )
            bars = []
            failure = None
            if sym not in tokens:
                failure = "TOKEN_MISSING"
            else:
                await asyncio.sleep(0.36)
                try:
                    resp = await client.get_historical(
                        tokens[sym], "minute", day + " 09:15:00",
                        day + " 15:30:00", continuous=False, oi=False)
                    bars = resp.get("candles", []) if isinstance(resp, dict) else []
                except Exception as exc:
                    failure = type(exc).__name__
            inputs[sym] = {"quote": q, "candles": bars,
                           "causal_ticks": [vars(t) for t in tape.by_symbol[sym].ticks if t.causal]
                           if sym in tape.by_symbol else []}
            hydrated = False
            if not failure:
                try:
                    hydrated = service._replay_symbol_hybrid(runner, sym, bars, tape, q, now)
                    if hydrated and same_snapshot:
                        service._apply_quote_sample(runner, sym, q, now.strftime("%H:%M:%S"))
                except Exception as exc:
                    failure = type(exc).__name__
            state = runner.engine.get_state(sym)
            row = project_row(sym, state, q)
            actual = [row[k] for k in ("direction", "entry", "exit", "stoploss")]
            wanted = [direction, entry, target, stop]
            comparable = bool(hydrated and not failure and same_snapshot)
            core_match = comparable and actual == wanted
            result = {
                "symbol": sym, "comparable": comparable,
                "core_match": core_match,
                "direction_match": comparable and actual[0] == direction,
                "expected": wanted, "actual": actual,
                "source_time": source_time, "actual_time": row["signal_time"],
                "quote_clock": quote_clock, "quote_ltp": q.get("last_price"),
                "expected_ltp": ltp, "snapshot_matches": same_snapshot,
                "history_rows": len(bars), "causal_ticks": len(inputs[sym]["causal_ticks"]),
                "data_source": runner.data_sources.get(sym), "error": failure,
            }
            results.append(result)
            print(json.dumps(result, default=str, allow_nan=False), flush=True)
        report = {
            "session_date": day, "source": fixture["source"],
            "total_symbols": 42, "comparable": sum(r["comparable"] for r in results),
            "core_matches": sum(r["core_match"] for r in results),
            "direction_matches": sum(r["direction_match"] for r in results),
            "prior_core_matches": fixture["prior_core_matches"],
            "prior_direction_matches": fixture["prior_direction_matches"],
            "rows": results,
            "qualification": "Development-session benchmark, not independent validation or profitability evidence.",
        }
        report["core_match_pct"] = round(100 * report["core_matches"] / 42, 2)
        report["benchmark_90pct_met"] = report["comparable"] == 42 and report["core_matches"] >= 38
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "inputs.json").write_text(json.dumps(inputs, default=str, allow_nan=False))
        (args.output / "parity.json").write_text(json.dumps(report, indent=2, allow_nan=False))
        print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    finally:
        await accounts.release_client(str(account.id))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tape-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    asyncio.run(main(parser.parse_args()))
