# Arc capital and result reconciliation — CV-57/58

2026-11-25. Audit only. Candidate #831 pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, unified engine blob aa6a6ef7816d0ebfb5557e20af911307d37229a2, schema blob cc5e754def2e19f0c8ee7f80472aba1aef85397c. No production code or controls changed.

## CV-57 — inconsistent ledger inputs not detected at metrics boundary (proposed P1 conditional defensive validation; ARC-RCA-017/018/022/056)

Executed python /mnt/data/arc-reconciliation-audit/probe.py using pandas 2.2.3 and NumPy 2.3.5. Exact source LF-joined lengths/FNV-1a verified against fresh GitHub reads: _bar_date L277–286 225/cccc2a7b; _session_ratios L834–854 1022/c1716e84; _compute_metrics L855–995 4964/00e91637. All three original functions executed using SimpleNamespace substitutes for trade, equity and output schemas. Not a full engine import. Harness SHA256 cee9738eb75ebd4eb54681defbea682da22924963769da7275e490e70e95b1ba; output SHA256 0c12e3e69d07fd475fbfd020516456199e47035fd2169cde6d398888c5f2369d. First run verified two fingerprints; second verified all three and reproduced the same outcomes; count once.

Proposed invariant for closed finite replay without deposits, withdrawals or open terminal inventory: ending equity equals initial equity plus sum of realized net PNL (cent precision); final marked equity equals ending capital; with zero completed trades and no open terminal positions, all equity should be flat in this engine. Reject/mark inconsistent results rather than report valid performance.

Initial capital INR 1000 in all fixtures:
| Fixture | Ledger net | Ending capital | Final mark | Reported net PNL | Result |
|---|---:|---:|---:|---:|---|
| Balanced +20,-10 | 10 | 1010 | 1010 | 10 | PASS |
| Flat no trades | 0 | 1000 | 1000 | 0 | PASS |
| Loss -100 | -100 | 900 | 900 | -100 | PASS |
| Inconsistent ending capital | 10 | 1100 | 1100 | 100 | FAIL |
| Inconsistent terminal mark | 10 | 1010 | 950 | 10 | FAIL |
| Empty ledger inconsistent capital | 0 | 1100 | 1100 | 0 | FAIL |
| Empty ledger mark falls to 900 then recovers | 0 | 1000 | 1000 | 0, drawdown 0% | FAIL |

7 comparisons: 3 pass/4 fail. The fourth failure specifically concerns contradictory no-trade/nonflat equity evidence; if a future engine supports legitimate open positions or cash movements the invariant must be extended rather than applied blindly. Source [metrics L855–995](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L855-L995) returns all zero metrics early for empty ledger and otherwise computes net PNL from ending minus starting capital without independent ledger or terminal curve reconciliation. Normal candidate engine updates capital from trade net PNL and explicitly terminal-liquidates, so corrupt input reachability is NOT demonstrated. This is a defensive boundary diagnostic, not an actual observed cash discrepancy or live-loss claim. Require cent-normalized capital, explicit cashflow and inventory semantics, independent conservation checks at result assembly, typed invalid-result status, negative fixtures and actual integrated multi-leg tests.

## CV-58 — partial exit details missing from exported trade record (source only; proposed P1, ARC-RCA-017/018/023, related CV-38)

[Exit leg and position valuation L405–435](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L405-L435) retain internal leg quantity, underlying price, gross, fee and day, but not exact intraday leg timestamp or modelled execution premium in that leg dictionary. [Trade construction L704–725](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L704-L725) exports final exit_time and exit_price, aggregate quantity/P&L/fees and partial_exit_qty only. [BacktestTradeLog schema L64–85](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/schemas/backtest.py#L64-L85) confirms absence of individual exit leg records. No serialization/runtime export test performed; no evidence of incorrect aggregation in valid earlier CV-38 fixtures. Aggregate gross and costs cannot independently certify timing, per-leg cost attribution and quantity reconciliation. Require versioned leg ledger with exact modeled execution time, side, contract/underlying price basis, quantity, price/fee provenance, reason, realized PNL and remaining quantity. Distinguish estimated model values from genuine fill data. Preserve compatibility and avoid exposing credentials. Source-only subcase, no new counted comparison.

## Reconciliation and limitations

Prior 333 reported distinct targeted comparisons (189 pass/144 fail or mismatch) not rerun; 7 new (3 pass/4 fail) -> 340 cumulative reported (192 pass/148 fail or mismatch). 58 supplemental CV subcases mapped to unchanged 61 canonical records. 0 verified closures and 0/10 fully verified readiness gates. Earlier exact checkout DNS, CI logs and empty cloud wallet blockers not retested. No full regression, authentic market replay, actual runtime or Arc To-do access, or authorized implementation. No production or broker changes.
