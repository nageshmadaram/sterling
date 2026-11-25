# Arc strategy, backtest and execution reliability — issue and root-cause ledger

Date: 2026-11-25. Source baseline: `b535eca9bbcfc840f6f421404b0b447d9b925552` (Sterling `main` at audit branch creation). Status: source-level investigation; **no correction, production deployment or live broker verification is claimed**.

## Product naming and boundaries

The user-facing trading workspace is **Arc** (formerly KITE). Keep internal `/kite`, `frontend/src/components/kite` and broker/Kite identifiers intact until a separate compatibility-reviewed migration is authorized. The user-facing task destination is **Arc > To-do**; the current CLI is still `scripts/sterling_todo.py`.

User objective: reliable create/edit/version strategies, correct entry/exit and order lifecycle, realistic historical testing, auditable loss/profit reporting, and strategy enhancement without UI-only churn. UI regressions and strategy-quality/execution correctness must be tracked separately.

### Evidence key
- **CONFIRMED-SOURCE:** behavior directly visible in committed source, not necessarily observed in a deployed build.
- **REPORTED:** user symptom; not independently reproduced.
- **HYPOTHESIS:** plausible consequence needing runtime/market-data evidence.
- **UNKNOWN:** no evidence available yet.

## Prioritized findings

| ID | Priority | Status | Finding / actual root cause or open question | Consequence and required action |
|---|---|---|---|---|
| ARC-STRAT-001 | P0 | CONFIRMED-SOURCE | `_load_backtest_candles` silently manufactures `REPLAY_SIM` OHLCV when live historical data is missing or fewer than 20 bars. Production-named endpoint still returns results. | Report could be interpreted as historical strategy performance. **Fail closed for real-data research** with explicit typed provider error; keep synthetic simulations only in a separate opt-in test facility. |
| ARC-STRAT-002 | P0 | CONFIRMED-SOURCE | For Kite symbols missing from `_KITE_HISTORY_TOKENS`, code fetches **NIFTY 50** candles rather than the requested instrument, then rewrites the output symbol back to the request. | Wrong-instrument returns and lot sizing cannot validate the selected stock/contract. Reject unavailable instruments; require exact identity and historical token matching. |
| ARC-STRAT-003 | P0 | CONFIRMED-SOURCE | Arc backtest scope UI sends `INDICES (...)`, `FNO_PORTFOLIO (...)`, or `ALL_FNO_STOCKS (...)` as **one symbolic label**; unified backend runs **one** candle series with no per-instrument portfolio aggregation. | A multi-instrument selection is not demonstrated to run a multi-instrument research campaign; disable those scopes until a real portfolio engine is implemented/tested. |
| ARC-STRAT-004 | P0 | CONFIRMED-SOURCE | Backtest UI announces `REAL DATA: ... ENGINE` **before data has been retrieved**, and colors the fallback status green even for `REPLAY_SIM`. | Misleading trust signal. Show `NOT VERIFIED` until success and source provenance, clearly mark synthetic and prevent misleading performance certification. |
| ARC-STRAT-005 | P0 | CONFIRMED-SOURCE | API tests assert successful responses for data-provider requests without requiring provider-backed bars; a test explicitly accepts replay of `SBIN` as NIFTY 50, and `sample_real_candles` is actually generated with NumPy. | Tests certify API shape but not market-data fidelity. Replace misleading acceptance tests with negative tests for missing history/provider and exact instrument validation; retain properly labeled synthetic unit fixtures. |
| ARC-STRAT-006 | P1 | CONFIRMED-SOURCE | Unified API advertises six backtest strategy IDs but `UnifiedBacktestPane` filters picker to `supertrend` and `ema_trend`. | Inconsistent discovery/availability. Explicitly categorize release-ready, research-only and unsupported strategies; provide capability-based picker and reasons. |
| ARC-STRAT-007 | P1 | CONFIRMED-SOURCE | API strategy descriptions do not consistently match actual signal formulas: `supertrend` described as triple/Hull/multi-timeframe but signal code uses two SuperTrends plus EMA50; `adaptive_edge` is described as POC/order-flow but backtest uses rolling high/low, VWAP and ATR; `navigator` describes gamma walls but backtest uses Bollinger/Keltner. | A user may test a different hypothesis from the strategy that was advertised. Align descriptions with code and provide immutable strategy-version/parameter manifests; verify separately whether live engine intentionally differs. |
| ARC-STRAT-008 | P1 | CONFIRMED-SOURCE | Python `hash(sym + timeframe + provider)` supplies the synthetic RNG seed. Python process hash randomization makes this nonportable across processes. | Same request may yield different simulated series after restart; use stable seed for test-only simulations and never compare those returns with historical performance. |
| ARC-STRAT-009 | P1 | CONFIRMED-SOURCE | Kite and TrueData historical fetch exception handlers use `except Exception: pass`, eliminating causal error details before simulated fallback. | Provider/permission/rate-limit/history errors are obscured. Return typed, traceable error and safe operator diagnostics; never expose secrets. |
| ARC-STRAT-010 | P1 | CONFIRMED-SOURCE | Production `release_scope.py` allows four live-originator IDs, while the unified research API offers different IDs; `ema_trend` is only simulated; advisory/research flows are separate. | Strategy discovery, backtesting and live eligibility are different contracts. Add explicit capability mapping so UI never implies a research strategy is live-executable. Do not relax SAFE_MODE or originator policy. |
| ARC-STRAT-011 | P1 | REPORTED / UNKNOWN RCA | Creating a strategy, saving it, modifying an existing strategy and publishing updates reportedly do not work. | Trace actual Arc page -> UI mutation -> API -> auth/workspace -> schema -> persistence -> version activation; reproduce each failing request with redacted trace and immutable test fixture. No root cause established yet. |
| ARC-STRAT-012 | P0 | REPORTED / UNKNOWN RCA | Entries, exits and stop/target behavior reportedly do not work; actual profit/loss and backtesting reportedly show losses. | Distinguish genuine negative expectancy from discrepancies in market data, signal timing, order state, broker fills, protective exits and P&L attribution. Require event-by-event journal and broker reconciliation; no profitability guarantee or inferred cause. |
| ARC-STRAT-013 | P1 | HYPOTHESIS requiring research | Options returns may rely on modelled premium/delta/theta rather than actual dated option-chain candles (UI explicitly labels `modelled_premium`). | Validate exact strike/expiry, historical option OHLC, contract multiplier and trading charges. Modelled premium studies must be conspicuously segregated from broker-realistic option backtests. |
| ARC-STRAT-014 | P2 | CONFIRMED-SOURCE | Two adjacent `Run Backtest` buttons invoke the same mutation in `UnifiedBacktestPane`. | Duplicated UI path can confuse operation. Remove one with a focused frontend regression; this is not the cause of strategy losses. |

## Source references

1. `backend/app/api/v1/endpoints/backtest.py`: [historic candle loader, synthetic fallback, unsupported symbol proxy, unified backtest endpoint](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py).
2. `frontend/src/components/backtest/UnifiedBacktestPane.tsx`: [strategy filter, multi-scope request, data status and duplicate submit](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx).
3. `backend/app/engines/backtest/unified_engine.py`: [implemented signal formulas](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py).
4. `backend/tests/api/test_unified_backtest_api.py`: [provider and proxy tests](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/api/test_unified_backtest_api.py).
5. `backend/tests/engines/test_unified_backtest.py`: [synthetic test fixture](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/engines/test_unified_backtest.py).
6. `backend/app/core/release_scope.py`: [production originator contract](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py).
7. `frontend/src/components/kite/ClassicMobileNavigation.tsx`: [Arc user-facing navigation](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/ClassicMobileNavigation.tsx).

## Ordered remediation / acceptance

1. **P0 truth gate.** In an isolated branch, add exact instrument-identity and provider-provenance validation; refuse synthetic or unrelated index candles for real performance results. Write negative tests for missing provider, unknown symbol, and multi-universe requests. Verify error body and unchanged live broker state.
2. **P0 isolate live/research.** Do not alter broker trading settings, credentials, orders, positions, global HALT, SAFE_MODE, or production originator allowlist. A passing UI test is not proof of strategy quality or permission to send orders.
3. **P1 CRUD investigation.** Capture the exact create/edit/update request and response in a controlled test account, check optimistic state vs durable DB state, version history, workspace authorization and UI cache invalidation. Create regression reproducer before fixing.
4. **P1 entry/exit lineage.** For each sample trade record: strategy-version hash, candle/instrument provenance, closed-bar time, signal timestamp, decision, risk sizing, order intent, broker acknowledgement, partial fills, protective-order state, exit reason, realized/unrealized P&L and costs. Match broker ledger; unknown data is not zero.
5. **P1 research standard.** Rebuild with historical instrument-matched series, complete fills/fees/slippage and expiry rules, chronological train/validation/test splits, walk-forward out-of-sample and negative controls. Calculate expectancy, drawdown, variance and confidence limits; mark uneconomic configurations as rejected.
6. **P1 product coherence.** Match menu names and backtest formulas to actual runtime strategy version; show unsupported scope/strategy explicitly, with user-actionable diagnostics. No unsupported claim of a 180-stock scan or guaranteed edge.
7. **P2 evidence and release.** Run targeted and complete affected tests on an actual checkout. Review precise diff and broker safety compatibility. Prepare PR; no merge/deploy until evidence and authorization for these backend changes. Verify deployed SHA separately if subsequently released.

## Verification required from the actual Arc runtime

- Arc > To-do: save and read back work records; unique ID and status must be real.
- Arc > Strategies: create a unique test strategy, refresh, edit, version, roll back, and check persistence/permission errors (paper/research only).
- Arc > Backtest: run a *known missing* instrument and an offline provider; expect an explicit **error**, no fabricated P&L. Run exact supported instrument on verified historical data; expect immutable source metadata.
- Arc > Trading: compare deterministic paper signals/entries/exits to the historical replay; verify broker reconciliation and protection logic without placing a live order.
- All tests on this branch: **NOT RUN** (documentation-only source analysis).

## Delivery and limitations

This is a recorded investigation, **not** a code fix, passing regression, independently approved release or deployed app feature. Current chat has no authenticated Sterling operator database/host; therefore no live Arc > To-do entry has yet been saved/read back. The repository's pending work record is the durable handoff and must be reconciled when the operator runtime is available.
