# Arc historical lot-size and transaction-cost arithmetic — CV-43/44

2026-11-25. Documentation-only audit. Candidate #831 immutable head f8ef31de48c10d2f143691eeb96d9bb4c672e219. No change to application code, risk, order admission, broker state, or deployment.

## Reproducibility

Ran Python /mnt/data/arc-lot-cost-audit/probe.py; output results.txt. Source excerpts checked against remote LF-joined character count and FNV-1a before execution:
- backend/app/services/lot_sizes.py, blob 0d7c3c7d6d48d50ebcab37e326a0a74eee913f73, L26–143: 4789/ad7944d3.
- backend/app/services/snapback_costs_v2.py, blob 46daf1d4e968f7aea639132af6dd175b7dd169ef, L25–56: 1126/78b4d878.
- backend/app/services/simulation/charges.py, blob 99a57263e424a388fa3b8703b30c5e3f3c727b31, L83–109: 1076/f3b6ff15.
- backend/app/engines/backtest/unified_engine.py, blob aa6a6ef7816d0ebfb5557e20af911307d37229a2, L384–403: 1064/06d163ef.

Harness SHA256 4734eb12d19e6988e91377855ccb2e763a220d3682137437998360e13ba41537. Output SHA256 483c56081caf9eef5cb958c672b6569a179b65f32f78aac2d7dfe969c9e90739. Initial hash checks stopped before execution due to a missing terminal LF and leading-zero display mismatch; corrected both, all four checks then matched. Actual final execution completed 20 comparisons, 17 pass/3 fail. Local mock instrument-master cache and request object, no broker access, no integrated module import. Fee oracle independently evaluates arithmetic using repository configured rate constants, not externally verified statutory rates.

## CV-43 — first-match instrument master depends on row order (proposed P0; ARC-RCA-002/013/056)

[Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/lot_sizes.py#L112-L143). The master maps canonical underlying to the first acceptable positive lot size and ignores subsequent matching rows, without contract expiry, segment or exact instrument identity selection. Two hypothetical NIFTY rows: CE lot 65 expiry 2026-12-29, FUT lot 75 expiry 2026-11-24. [CE,FUT] returned 65, [FUT,CE] returned 75 (1 fail). Homogeneous row order remains invariant (1 pass). These are synthetic adversarial fixtures, not assertions of actual simultaneous exchange listings. 75/65-1 = 15.38% quantity scaling; realized economic impact unknown. Require exact as-of contract identity, exchange/segment/expiry, deterministic resolution and refusal on ambiguous conflicting records. Verify with actual instrument snapshots, not underlying-only map.

## CV-44 — later master changes past sizing (proposed P0; ARC-RCA-013/020/056)

[Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/lot_sizes.py#L86-L110). When no dated index table exists, resolver uses supplied current master regardless of historic date. For index dates on/after latest table revision it also accepts supplied master. Same historical date with hypothetical later master A/B: SBIN 2025-01-01 returns 750/1500; NIFTY 2026-01-01 returns 65/75 (2 fail under proposed immutable historical evidence invariant). These are not verified exchange lot sizes or actual historical P&L. Four controls passed: explicit override 50; dated index pre-latest band 75; unknown no-master returns None; older-than-table tagged dated_table_pre_coverage. Positive control only verifies documented behavior, not official exchange lot sizes. Require versioned historical contract specifications with validity interval, explicitly qualified user override and provenance/coverage. No automatic closure.

## Transaction-cost arithmetic — 12/12 passed

Uses repository schedule at turnover 100000 INR and brokerage 20, no custom STT override. Eight current-rate cases at 2026-04-01 and four boundary differences versus 2026-03-31 pass (unrounded amounts):
| Segment | Venue | Buy | Sell |
|---|---|---:|---:|
| Option | BFO | 65.068 | 212.068 |
| Option | NFO | 68.6434 | 215.6434 |
| Future | BFO | 25.718 | 73.718 |
| Future | NFO | 27.8774 | 75.8774 |

Date-boundary differences: option sell +50, futures sell +30; both buys unchanged. The schedule's dates and rates, full historical charge components, rounding parity, actual contract notes, and CV-42 spot fee mapping remain unverified. No actual statutory compliance or live fee verification.

## Reconciliation

Prior 238 reported comparisons (132 pass/106 fail or mismatch) not rerun; new 20 (17 pass/3 fail) -> 258 cumulative reported (149 pass/109 fail or mismatch). 44 supplemental CV subcases linked to unchanged 61 canonical records. No defect closure or fully verified readiness gate. Full checkout/integrated regression, broker/runtime, genuine market replay, statutory source validation, historical instrument archives and Arc To-do persistence remain unverified. No deployment, production modification or live trading action.
