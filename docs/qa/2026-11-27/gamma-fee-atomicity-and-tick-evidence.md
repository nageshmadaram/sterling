# Gamma fee atomicity and market-data evidence — 27 November 2026

Follow-up on PR #874, against consolidated main 78a69c666b057692245c19c5777ab0ea779667cf.

## Changes
- Cumulative Gamma calculated charge settlement now validates exact account/order/strategy/contract/side/product and the current journal quantity/value under BEGIN IMMEDIATE, validates prior additive charge events, and appends only the incremental charge in the same FULL-sync SQLite transaction. Repeated identical watermark is a no-op; conflicting total, stale watermark, overlap or malformed evidence refuses. Legacy no-intent exit path requires an exact account-bearing exit receipt; this is not proof of complete broker order history.
- Signed fee settlement refuses an order with an existing separate fee debit under its writer transaction. The recovery reader also checks overlap before skipping costed Gamma intents, rejects absent order IDs and malformed settled receipts. Does not retroactively correct historical accounting or prevent all possible duplicate gross-P&L paths.
- Live Gamma watchlist ranking refuses missing/invalid OI in geometry-qualified strikes rather than silently ranking a partial chain. Irrelevant strikes are removed before invoking the original selector. Explicit zero OI remains measured. Existing rank thresholds are unchanged.
- Tick parsing refuses malformed/out-of-range numeric timestamps, invalid token, price and volume. Last trade time alone cannot establish quote observation time. Naive Kite quote timestamp is interpreted as IST (provider assumption to verify). Paper polling preserves missing volume as unknown. Invalid ticks are skipped, not fabricated. This does not prove gap-free or exchange-sequenced reconstruction; same timestamp ordering and full stream completeness remain open.

## Executed local isolated verification
Exact function text copied from remote source and matched against remote length/FNV-1a:
- gamma_fee_settlement.py from SOURCE through immediately before def settle(uid: 4567 characters, 1b5ac0db.
- gamma_move_scanner.py _ranking_evidence_complete through before async def _watchlist_stage: 816 characters, 585db899.
- gamma_move_scanner.py _tick_ts_ms through before def _ensure_runtime_day: 1103 characters, 527d5a13.
- Python output: PASS 24 / 24 []; Rank 23 / 23; Tick 17 / 17.
- Settlement probe used real temporary SQLite database with minimal fixtures for three tables, separate connections and BEGIN IMMEDIATE; 24 parallel invocations returned one inserted debit and 23 idempotent no-ops. Includes stale fill, changed total, cumulative partial fee, malformed amount/history, owner/product/order conflicts, legacy receipt and signed ledger overlap. Does not import full app or run production DB.
- Scanner probes used fixture implementations of unchanged numeric/geometric helper dependencies; tested only two copied functions, not watchlist or runtime integration.
- Authored 5 further fee regression tests and 26 scanner parameterized test instances. Not run in the full application. Reciprocal signed fee guard, new recovery query and paper adapter integration have not been executed. Existing tests from previous PR work remain pending.

## Release constraints
No broker contract note or cash ledger evidence, no verified full app regression, no production deployment or live activation. Fees are broker-calculated, not reconciled actual charges. Shared and Gamma separate books still require full product-aware ownership; historical mixed/overlapping cost basis remains unallocated. Current-session fee recovery, cross-day settlement, shared fault-marker concurrency, provider timestamp semantics, full tick-volume continuity and causal reconstruction require further work.
