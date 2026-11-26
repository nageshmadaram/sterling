# Arc regression funding contract — CV-49/50

2026-11-25. Audit only. Candidate #831 immutable head f8ef31de48c10d2f143691eeb96d9bb4c672e219. Main b535eca9bbcfc840f6f421404b0b447d9b925552. No application/test code, risk policy, broker action or deployment changed.

## CV-49 — stale execution-test funding expectation (proposed P1; ARC-RCA-005/056)

[Existing test L74–111](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/tests/unit/test_backtest_sim_alignment_20261101.py#L74-L111), blob 1b65337385924b3f478d70bc75298bd9d5246d27. Test forces LONG at index 20, requests NIFTY 50 futures 1 lot, zero slippage, asserts trades exist and fill at index 21 open, qty 65. It does not set starting capital; [schema L50](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/schemas/backtest.py#L50) defaults to 100000. [Candidate engine L516–536](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L516-L536) rejects if capital < basis*qty+entry_fee; non-option basis is fill price. This is deliberately unleveraged accounting, not actual broker margin.

Actual executed command: python /mnt/data/arc-test-contract-recheck/probe.py (Python 3.13.5, NumPy 2.3.5, pandas 2.2.3). Exact source fixture L74–85 matched length/FNV 548/1e917a6b, reused original literal fragments independently checked: lot L26–143 4789/ad7944d3; cost L25–56 1126/78b4d878; STT L83–109 1076/f3b6ff15; order L384–403 1064/06d163ef; predicate L532–536 250/6f78daf5. Actual fixture signal 2026-05-04 10:55, next open 11:00, price 24037.24, qty 65 (dated table), notional 1562420.60, fee 90.4309787444, required 1562511.0309787444. All rates are repository configured, not verified actual broker charges.

| Case | Expected admission | Actual | Result |
|---|---|---|---|
| Existing test expectation at 100000 | yes | no | FAIL |
| Candidate policy at 100000 | no | no | PASS |
| Exact required capital | yes | yes | PASS |
| One paisa below required | no | no | PASS |
| Capital 2000000 | yes | yes | PASS |

Five new isolated comparisons (4 pass,1 fail against legacy test expectation). No full engine or original pytest execution. The failure is a reproducible test-contract inconsistency, not evidence the new conservative funding check is wrong or the observed CI failure is caused by this case. Candidate actual test suite requires exact checkout. Existing test should independently supply enough capital for chronology and keep negative underfunding assertions; do not weaken admission. If real margin simulation is needed, obtain dated verified margin evidence and explicit owner-approved model, not invented leverage.

Harness SHA256 5f726dd87ca5fa8eb47122aa1e07079de7c9dcc8c6a62a94827e46540bddb2ee; stdout 6cb3dccd8edfeff0a8aac904742f710e56268461b2afa974be0b0002bad59da7.

## CV-50 — vacuous conditional regression assertions (proposed P1; ARC-RCA-005/022/056)

[Candidate tests L22–158](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/tests/engines/test_unified_backtest.py#L22-L158), blob 4f98e7ded3e7aa4bfb02916896f8a90b70a27053. test_unified_backtest_execution_and_frictions and test_unified_backtest_dynamic_mode guard trade assertions with len(result.trades)>0; test_monte_carlo_resampling_on_sufficient_trades guards with >=5. All use default futures, 100000 capital; first two 2 lots, third default 1. Exact source fixture L22–45 length/FNV 831/31faf5e5. Executed coverage_probe.py, importing prior harness (five comparisons rerun, not additional unique cases) and calculating lower-bound notional across actual deterministic 150 rows, both directions at configured .5 slippage; ignored nonnegative fees. Minimum 3178081.40 for two lots, 1589040.70 for one lot. All exceed initial capital. No position can be funded under these fixtures and candidate rule, so conditional trade-specific assertions are unreachable even if signals occur. These are three coverage diagnostics, not additional counted comparisons or full-suite failures. The fixture is synthetic despite sample_real_candles naming. Require forced eligible signals, adequate capital and explicit minimum trade-count assertion for positive cases; separate no-signal/insufficient-capital controls; measure branch coverage and validate Monte Carlo with funded trades. No claim all candidate tests vacuous; later controlled fixture tests include explicit trade counts.

Coverage harness SHA256 11e773a16e72cd1b44f1a5d793a6c7674bf24a3c7a6f3e0dfd7491a0464c01b8; stdout 53711795ddcfff0d2c2b1bb74981325f1680b88007da22826f1a9326e23c24ea.

## Reconciliation

Prior 274 reported distinct comparisons (160 pass/114 fail or mismatch) plus 5 new (4 pass/1 fail) -> 279 cumulative reported (164 pass/115 fail or mismatch). 50 supplemental CV subcases, 61 canonical records unchanged, no verified closure or readiness gate. Prior 274 not rerun in full; rerun of this new five not double-counted. Direct checkout unavailable (DNS), Docker absent, cloud wallet empty previously confirmed. Full repo imports/tests not executed, actual CI failure cause remains unknown. No change to production or candidate code. No claim of new independently confirmed live bugs or economics.
