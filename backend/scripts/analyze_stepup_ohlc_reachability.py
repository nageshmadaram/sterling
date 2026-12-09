"""Research only: finite-state OHLC reachability, not a signal generator.

Given complete candle OHLC, test all finite sequences of in-range price
observations consistent with O first, H and L visited, C last. Since the
ladder state transitions depend only on threshold comparisons, a finite
partition of price space suffices. No inferred event timestamp is emitted.
Opening state remains conditional on the existing first-bar seed rule.
No source label is used to choose a path or alter the engine.
"""
from __future__ import annotations

import argparse
from collections import deque
from copy import copy
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path

from app.engines.stepup.engine import (
    StepUpLadderEngine, V4_FACTORS, compute_level, compute_stop_distance,
    resolve_instrument_type,
)
from app.services import stepup_signals as service

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/stepup_php_20261209.json"


def core(state):
    if not state.active:
        return (None, None, None, None)
    return (state.direction, float(state.entry_price),
            float(state.target_price), float(state.initial_stop))


def analyze(sym, day, inp):
    if inp.get("causal_ticks"):
        return {"symbol": sym, "status": "OBSERVED_TICKS_REQUIRE_ORDERED_ANALYSIS"}
    bars = service._parse_1m_candles(day, inp.get("candles", []))
    start = service._hms_to_epoch(day, "09:15:00")
    stop = service._hms_to_epoch(day, "15:30:00")
    regular = [b for b in bars if b[0] < stop]
    if [b[0] for b in regular] != list(range(start, stop, 60)):
        return {"symbol": sym, "status": "INCOMPLETE_REGULAR_HISTORY"}
    if len({b[0] for b in bars}) != len(bars):
        return {"symbol": sym, "status": "DUPLICATE_BAR"}
    _, _, opening, high, low, first_close = bars[0]
    engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
    first = engine.seed_from_open_bar(
        symbol=sym, session_date=day, session_open=opening,
        bar0_close=first_close, ts="09:16:00", day_high=high, day_low=low)
    opening = Decimal(str(opening))
    itype = resolve_instrument_type(sym)

    # All prices at which the engine's direction or rung could change.
    # Between consecutive breakpoints the core transition is constant.
    boundaries = set()
    for k in [0, *V4_FACTORS[itype]]:
        level = compute_level(opening, k, itype)
        if level <= 0:
            continue
        dist = compute_stop_distance(sym, level, explicit_type=itype)
        boundaries.update((level, level - dist, level + dist))
    boundaries = sorted(boundaries)
    representatives = {}

    def register(state):
        key = (state.active, state.direction, state.entry_index)
        representatives.setdefault(key, copy(state))
        return key

    @lru_cache(maxsize=200000)
    def advance(key, px):
        if not key[0]:
            return key
        # Fixed clock is an internal abstract-state placeholder only:
        # the algorithm returns possible CORE states, never signal times.
        state = copy(representatives[key])
        state.last_ts = None
        engine._states[sym] = state
        engine.on_tick(symbol=sym, ltp=px, session_open=opening,
                       session_date=day, ts="09:16:00")
        return register(engine.get_state(sym))

    def keys_to_core(keys):
        return sorted({core(representatives[k]) for k in keys}, key=str)

    def candidates(lo, hi):
        cuts = sorted({lo, hi, *(p for p in boundaries if lo <= p <= hi)})
        return cuts + [(a + b) / 2 for a, b in zip(cuts, cuts[1:])]

    def flags(px, lo, hi):
        return (1 if px == lo else 0) | (2 if px == hi else 0)

    def bar_reach(prior, o, h, l, c):
        # O is observed first. Thereafter arbitrary finite observations
        # in [L,H] are allowed; both extrema must be visited before C,
        # except when C itself is an extremum.
        prices = candidates(l, h)
        visited = {(advance(k, o), flags(o, l, h)) for k in prior}
        pending = deque(visited)
        ends = set()
        while pending:
            key, seen = pending.popleft()
            if (seen | flags(c, l, h)) == 3:
                ends.add(advance(key, c))
            for px in prices:
                nxt = (advance(key, px), seen | flags(px, l, h))
                if nxt not in visited:
                    visited.add(nxt)
                    pending.append(nxt)
        return ends

    def sampled_reach(prior, h, l, c, force_close):
        # A polling publisher need not observe any given exchange extremum,
        # opening trade, or even candle close. Optional in-range samples
        # form a finite closure; this is a possibility bound, not inference
        # of the source publisher's actual sample schedule.
        prices = candidates(l, h)
        visited = set(prior)
        pending = deque(visited)
        while pending:
            key = pending.popleft()
            for px in prices:
                nxt = advance(key, px)
                if nxt not in visited:
                    visited.add(nxt)
                    pending.append(nxt)
        return {advance(k, c) for k in visited} if force_close else visited

    def confirmed_extreme(key, price, fraction):
        # Exploratory uniform excursion filter. O/C and closing quotes are
        # always observed in this proxy; H/L are included only when the
        # first active threshold is crossed by the specified fraction of
        # the current stop distance. No source labels enter this rule.
        st = representatives[key]
        if not st.active:
            return key
        margin = abs(st.entry_price - st.initial_stop) * fraction
        if st.direction == "BUY":
            qualifies = (price <= st.initial_stop - margin
                         or price >= st.target_price + margin)
        else:
            qualifies = (price >= st.initial_stop + margin
                         or price <= st.target_price - margin)
        return advance(key, price) if qualifies else key

    initial = register(first)
    possible = {initial}
    sampled = {initial}
    sampled_with_closes = {initial}
    paths = {"close_only": initial, "O_H_L_C": initial, "O_L_H_C": initial}
    fractions = tuple(map(Decimal, ("0.025", "0.05", "0.075", "0.1", "0.125", "0.2", "0.25", "0.5")))
    for order in ("HL", "LH"):
        for fraction in fractions:
            paths[f"excursion_{order}_{fraction}"] = initial
    ambiguous_minutes = 0
    evidence = []
    for ts, hms, o, h, l, c in bars[1:]:
        o, h, l, c = map(lambda p: Decimal(str(p)), (o, h, l, c))
        previous = possible
        possible = bar_reach(previous, o, h, l, c)
        sampled = sampled_reach(sampled, h, l, c, False)
        sampled_with_closes = sampled_reach(sampled_with_closes, h, l, c, True)
        assert possible and sampled and sampled_with_closes, (sym, hms)
        if len(possible) > 1:
            ambiguous_minutes += 1
        if len(possible) != len(previous) or possible != previous:
            evidence.append({"bar_start": hms, "ohlc": [float(p) for p in (o,h,l,c)],
                             "possible_core_states": keys_to_core(possible)})
        for policy, sequence in (
            ("close_only", (c,)),
            ("O_H_L_C", (o, h, l, c)),
            ("O_L_H_C", (o, l, h, c)),
        ):
            for price in sequence:
                paths[policy] = advance(paths[policy], price)
        for order, extremes in (("HL", (h,l)), ("LH", (l,h))):
            for fraction in fractions:
                policy = f"excursion_{order}_{fraction}"
                key = advance(paths[policy], o)
                for extreme in extremes:
                    key = confirmed_extreme(key, extreme, fraction)
                paths[policy] = advance(key, c)

    # Include the real closing quote only at its validated source clock.
    q = inp.get("quote") or {}
    quote_used = False
    try:
        _, epoch, _, _ = service._extract_quote_timing(q, day, "")
        qopen = (q.get("ohlc") or {}).get("open")
        px = q.get("last_price")
        if (epoch > bars[-1][0] + 60 and service._valid_price(px)
                and service._valid_price(qopen) and Decimal(str(qopen)) == opening):
            px = Decimal(str(px))
            possible = {advance(k, px) for k in possible}
            sampled = {advance(k, px) for k in sampled}
            sampled_with_closes = {advance(k, px) for k in sampled_with_closes}
            paths = {name: advance(k, px) for name, k in paths.items()}
            quote_used = True
    except (ValueError, TypeError):
        pass

    return {
        "symbol": sym, "status": "ANALYZED", "bars": len(bars),
        "quote_used": quote_used, "ambiguous_minutes": ambiguous_minutes,
        "possible_final_core_states": keys_to_core(possible),
        "sampled_possible_final_core_states": keys_to_core(sampled),
        "sampled_with_closes_final_core_states": keys_to_core(sampled_with_closes),
        "policy_results": {name: core(representatives[k]) for name, k in paths.items()},
        "last_state_set_changes": evidence[-15:],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.inputs.read_text())
    fixture = json.loads(FIXTURE.read_text())
    expected = {row[0]: tuple(row[1:5]) for row in fixture["rows"]}
    assert len(expected) == 42 and set(data) == set(expected)
    rows = []
    for sym in expected:
        result = analyze(sym, fixture["session_date"], data[sym])
        wanted = expected[sym]
        possible = result.get("possible_final_core_states", [])
        result["expected"] = wanted
        result["expected_reachable"] = wanted in possible
        result["expected_unique"] = possible == [wanted]
        result["sampled_expected_reachable"] = wanted in result.get("sampled_possible_final_core_states", [])
        result["sampled_with_closes_expected_reachable"] = wanted in result.get("sampled_with_closes_final_core_states", [])
        result["policy_matches"] = {name: state == wanted
            for name, state in result.get("policy_results", {}).items()}
        rows.append(result)
        print(sym, "reachable=", result["expected_reachable"],
              "unique=", result["expected_unique"],
              "possible=", possible, flush=True)
    summary = {
        "total": len(rows),
        "analyzed": sum(r["status"] == "ANALYZED" for r in rows),
        "expected_reachable": sum(r["expected_reachable"] for r in rows),
        "expected_unique": sum(r["expected_unique"] for r in rows),
        "sampled_expected_reachable": sum(r["sampled_expected_reachable"] for r in rows),
        "sampled_with_closes_expected_reachable": sum(r["sampled_with_closes_expected_reachable"] for r in rows),
        "policy_matches": {p: sum(r["policy_matches"].get(p, False) for r in rows)
            for p in sorted({p for r in rows for p in r["policy_matches"]})},
        "policy_mismatches": {p: [r["symbol"] for r in rows if not r["policy_matches"].get(p, False)]
            for p in sorted({p for r in rows for p in r["policy_matches"]})},
        "qualification": "Conditional on opening seed and price-observation model. Reachable is not actual or probable. Fixed extreme-order and excursion-filter policies are in-sample sensitivity tests, never production evidence. Sampled reachability is an outer bound, not the true source sampling schedule.",
    }
    args.output.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(json.dumps(summary, indent=2))
    for r in rows:
        if r["symbol"] in ("ADANIENT", "TITAN", "ADANIENSOL", "JSWSTEEL"):
            print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
