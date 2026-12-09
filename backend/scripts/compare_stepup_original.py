"""Compare recovered original StepUp and current source on the same frozen market inputs.

End-of-day reconstruction only; the original uses an assumed O-H-L-C path and
can stamp a completed opening bar at 09:15:20. Those are not executable times.
No broker requests, orders, production writes or PHP-driven state corrections.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import sys

from app.services import stepup_signals as current, stepup_tape
from app.engines.stepup import project_row

FIELDS = ("direction", "entry", "exit", "stoploss")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load frozen original source")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class NullTape:
    def record_tick(self, **kwargs):
        pass

    def record_open(self, **kwargs):
        pass


def evaluate(service, project, inputs, fixture):
    day = fixture["session_date"]
    now = datetime.fromisoformat(day + "T23:59:59+05:30")
    runner = service.SessionRunner("research", "offline", 1, day)
    runner.tick_tape = NullTape()
    rows = []
    for ref in fixture["rows"]:
        sym, wanted = ref[0], ref[1:5]
        data = inputs[sym]
        ticks = [stepup_tape.TapeTick(**t) for t in data["causal_ticks"]]
        if ticks:
            # Same minute-only evidence is used for this comparison.
            raise ValueError("Original comparison requires the frozen minute-only benchmark")
        tape = stepup_tape.LoadedSessionTape({}, [], 0)
        if not service._replay_symbol_hybrid(runner, sym, data["candles"], tape, data["quote"], now):
            raise ValueError("Incomplete reconstruction: " + sym)
        service._apply_quote_sample(runner, sym, data["quote"], now.strftime("%H:%M:%S"))
        row = project(sym, runner.engine.get_state(sym), data["quote"])
        actual = [row[k] for k in FIELDS]
        rows.append({"symbol": sym, "expected": wanted, "actual": actual,
                     "match": actual == wanted, "actual_clock": row.get("signal_time"),
                     "expected_clock": ref[6]})
    return {"core_matches": sum(r["match"] for r in rows), "total": len(rows),
            "direction_matches": sum(r["actual"][0] == r["expected"][0] for r in rows),
            "exact_clock_matches": sum(r["actual_clock"] == r["expected_clock"] for r in rows),
            "mismatches": [r["symbol"] for r in rows if not r["match"]], "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-engine", type=Path, required=True)
    parser.add_argument("--original-service", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    original_engine = load_module("_stepup_original_engine", args.original_engine)
    original = load_module("_stepup_original_service", args.original_service)
    original.StepUpLadderEngine = original_engine.StepUpLadderEngine
    original.project_row = original_engine.project_row
    inputs = json.loads(args.inputs.read_text())
    fixture = json.loads(args.fixture.read_text())
    assert len(inputs) == len(fixture["rows"]) == 42
    report = {"original": evaluate(original, original_engine.project_row, inputs, fixture),
              "current": evaluate(current, project_row, inputs, fixture),
              "qualification": "Same frozen minute-only evidence. Original assumed OHLC order "
              "and synthetic clocks are historical proxies; not causal validation or profit evidence.",
              "promotion_eligible": False}
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: {k: v for k, v in value.items() if k != "rows"}
                       if isinstance(value, dict) else value
                       for key, value in report.items()}, indent=2))


if __name__ == "__main__":
    main()
