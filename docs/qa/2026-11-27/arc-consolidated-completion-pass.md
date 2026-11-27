# Consolidated four-strategy completion pass — 27 November 2026

Base main: 78a69c666b057692245c19c5777ab0ea779667cf. Existing candidate: PR #874. This continuation is one combined pass across four strategies and shared fee safety, not additional isolated branches.

## Implemented candidate scope

- Snapback: exact completed-boundary-to-open adapter invokes the canonical intraday evaluator (not the previous divergent Bollinger-only entry approximation). Explicit opt-in coarse-intraday warmup on calendar-verified adjacent regular cash sessions; 400-bar history cap, no missing-bar imputation. Require valid lot, tick-aligned nonboolean quote prices, explicit venue consistency, contiguous active-position decisions, reject unsupported entry filters, bind plan to the frozen policy hash and mark quote models degraded/non-authoritative. Existing same-session baseline remains available; no live threshold changed.
- SuperTrend: exact listed option identity includes expiry, lot and tick. Native premium replay accepts one currently listed lot, rejects invalid capital/cost/quantity and invalid replay timestamps. Synthetic replay cannot inspect a candle whose completion falls after the model horizon; unresolved mark uses the observed opening timestamp and opening price. Current listed metadata is not attestation of historical lot size, and execution-timeframe parity remains unverified.
- EMA Trend: computation failure and uncertain durable result publication are separate failure domains; no second terminal write on an uncertain commit. Cancellation drains pure thread computation before relinquishing the local slot (single cancellation path tested). Prior daily/weekly paper-only scope unchanged.
- Gamma-Unwind: sticky runtime blockers on cumulative-volume regression, missing OI, invalid tick price/volume and missing bar intervals; invalid OI candle not retained in reusable closed history. Require a causally prior spot observation for E1; equal timestamp spot/option decisions within a batch suppressed regardless of arrival ordering. Existing position management unchanged. Does not establish complete tick capture or cross-batch exchange sequencing.
- Fee recovery: cross-day cumulative signed-order evidence and old Gamma intent updates are refused rather than valued using today's undated calculator. Recheck session across broker awaits. Unique durable fault receipts and compare-and-set clearing prevent stale success erasing a newer fault. Move asynchronous recovery's database work off the event loop.

## Executed isolated verification

Exact remote fragments checked against source length/FNV-1a before compilation and execution; fixture dependencies explicitly substituted. No full application imported.
| Source fragment | Length | FNV-1a | Checks |
|---|---:|---|---:|
| intraday_features.py verified_warmup_predecessor | 2048 | 59d780d7 | 12/12 |
| backtest_service.py _resolve_option_token | 1301 | 63475e35 | 21/21 |
| snapback_replay.py _canonical_replay_setup | 1130 | cca4f5e6 | 10/10 |
| gamma_move_scanner.py _stream_check | 1369 | 66d4bf61 | 7/7 |
| ema_trend/replay.py _run | 1885 | 82383331 | 5/5 |
| fee_safety.py _write_fault and _clear_fault_if_unchanged | 980 | 04101b15 | 6/6 |

Total 61/61. Warmup fixtures use a synthetic weekday/close calendar, not real holiday verification; adapter tests use injected evaluator to verify units and timestamp handoff, not full canonical indicator computation. Resolver uses fake broker rows and exact quantity helper. Gamma fixture runtime tests verify blocker calculation only. EMA asynchronous worker tests cover success-publication exception, computation exception, no claim, cancellation drain and lost heartbeat. Fee marker tests execute on temporary SQLite using multiple transactions. Six source fragments compiled successfully. Added/updated application tests across Snapback, native backtest, EMA, Gamma and fee safety, not executed in the full application.

## Consolidated acceptance register

| Workstream | Candidate source status | Formal acceptance |
|---|---|---|
| Snapback signal parity and warmup | Implemented explicit research path | Full replay and economic validation pending |
| SuperTrend listed contract and horizon | Improved | Live execution-timeframe and contract-selection parity unverified |
| Gamma tick and fee correctness | Improved; atomic fee writer from prior pass | Complete broker sequence/volume evidence, runtime integration and recovery unverified |
| EMA publication and recovery | Implemented | Full application concurrency/reset and fault injection pending |
| Shared attribution and dashboard | Existing candidate | Build/browser/application tests pending |
| Product-aware canonical inventory | Partial: conservative diagnostic only | Requires audited schema/writer migration and complete broker position evidence; no speculative migration |
| Current account margin and cash | Partial: recorded commitments only | Authenticated broker snapshots and account reconciliation required |
| Contract notes and historical charge corrections | Unestablished | Actual dated broker statements required; no imputed historical fees |
| Economic baseline/OOS | Unestablished | Authentic market, order, fill and cost data required |
| Full regression and deployment | Blocked | Cloud shell returned empty machine-credit wallet; no integrated validation or deployment |

No new live permission, production deployment, source merge or economic certification in this continuation. Do not treat code changes or fixture passes as formally closed original defects. Existing PR #874 remains a single draft candidate.
