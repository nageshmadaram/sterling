# Sterling Arc implementation tracker

**Current status — 26 November:** The original baseline inventory below is historical. Continue from draft [PR #861](https://github.com/nageshmadaram/sterling/pull/861), candidate `933dc59b`, with [current criterion dispositions](arc-acceptance-closure-register.md) and [current implementation / host evidence](../2026-11-26/arc-engineering-continuation.md). Local regression is green; same-version card migration and exact candidate container checks are verified. Seven local software criteria have exact-source receipts; full formal0/61 and economic0/4 remain unaccepted for the documented reasons. The old unavailable checkout/runner/storage/session descriptions below are superseded where resolved. CI/CD and independent review waived by user; candidate deployment excluded by later instruction.

## Historical baseline snapshot


Snapshot 25 November 2026. Branch `candidate/arc-implementation-20261125`. Verified main `b535eca9bbcfc840f6f421404b0b447d9b925552`. Integration commit `c53216e5bb62d6f2b8304adbb34a4b15b0792f65`. The working change set is the commit containing this file. [Draft PR #835](https://github.com/nageshmadaram/sterling/pull/835).

## Baseline and evidence

The [pinned audit package](https://github.com/nageshmadaram/sterling/tree/d2142321be22f98482dc2750d3d792e238ae8fb3/docs/qa/2026-11-25) contains the issue register, dossiers, acceptance criteria and CV-01–61 follow-ups. Retain their mapping to canonical records. The latest audit records 411 reported targeted comparisons, 243 passes or expected outcomes, 168 mismatches and 322 reproduced checks. The counts below are a separate implementation run.

| Targeted group | Before | After |
|---|---|---|
| CV-61 exit evidence | 11 passed, 24 failed | 35 passed |
| Projection and allocation handoff | 1 passed, 3 failed | 4 passed |
| CV-28/29 signal causality | 10 passed, 6 failed | 16 passed |
| CV-52/53/54 request validation | 1 passed, 18 failed | 19 passed |
| Existing fill reconciliation and unified backtest modules | Baseline existing unified backtest 30 passed. Existing fill module not completely run at baseline. | 34 passed |
| CV-51 Kite historical candle boundaries | 1 passed, 6 failed | 7 passed |
| Direct replay candle evidence | 0 passed, 4 failed | 4 passed |
| CV-55 Adaptive Edge parameters and version alias | 2 passed, 14 failed | 16 passed |
| Existing Snapback intraday replay | Baseline not rerun | 54 passed |
| HTTP route contracts with isolated providers and auth fixture | Baseline not rerun | 13 passed, 4 TrueData/EMA cases deselected |
| Combined targeted backend run | Separate baseline runs per group | 202 passed, 4 deselected, 661 warnings |
| Unified Backtest operator UI | 3 passed, 2 stale expectations failed | 7 passed |
| Price Rules operator UI | Baseline not rerun | 13 passed |
| Combined targeted frontend run | Separate baseline run for Unified Backtest | 20 passed |

The tests imported pinned repository Python modules from a reconstructed source slice. They used a disposable SQLite database, fixture broker histories and synthetic candles for software checks. Python 3.12.14, SQLite 3.53.1, pytest 9.1.1, pandas 3.1.0 and NumPy 2.5.3. The 23 Python paths from the original candidates also passed byte-compilation using their verified Git blob contents. The focused frontend run used the repository lockfile with Node 24.22.3 and Vitest 5.0.3. It imported both UI components with their existing query and API fixtures. The targeted backend suite used the actual repository loader and router with fixture providers and test authentication. Pandas emitted pre-existing boolean inversion warnings.

Kite requests use IST bounds. The loader rejects out-of-window and off-session candles or timestamps off the requested interval grid. It skips a current candle until its configured session-relative close. Kite candle validation uses Sterling's versioned cash-market calendar, which currently verifies 2026 only. Sparse coverage and exact provider interval attribution still need authentic evidence. TrueData now requests documented index aliases for index symbols and uses bounded IST dates. Its completed-bar labeling, account entitlement, coverage, and transport tests remain open. [Kite history contract](https://kite.trade/docs/connect/v3/historical/). [TrueData index aliases](https://feedback.truedata.in/knowledge-base/article/list-of-all-indices). [TrueData continuous futures symbols](https://feedback.truedata.in/knowledge-base/article/symbols-format-truedata-velocity).

The shared allocation handoff reads reservations ahead of inventory and conservatively double-counts during overlap. The physical account versus owner allocation policy stays open pending binding checks in the actual runtime. The exact order endpoint supplies the scope for history fixtures omitting order ID. Supplied trades require order ID and unique trade ID. History average and weighted execution price are compared with a half-paise absolute tolerance for rounding. The V1/V2 volume-free VWAP path retains the prior EMA proxy until the current session has positive cumulative volume.

## Reproduction

From the backend of an authenticated checkout of this branch, install the Python 3.12 dependencies from `requirements.lock.txt`. Run the targeted suite and the full regression with a fresh disposable database path in a credential-free environment.

```bash
python -m pip install -r requirements.lock.txt
export STERLING_DB_PATH="$(mktemp -d)/sterling-pytest.db"
export ENVIRONMENT=test PAPER_TRADING=true REAL_PUBLIC_DATA=false DEFAULT_UNDERLYING=NIFTY
python -m pytest -q tests/services/test_canonical_fill_reconciliation.py \
  tests/services/test_exit_settlement_evidence.py \
  tests/services/test_reservation_projection_capital.py \
  tests/engines/test_unified_backtest.py tests/engines/test_unified_signal_causality.py \
  tests/engines/test_unified_backtest_request_validation.py tests/engines/test_unified_candle_evidence.py \
  tests/engines/test_adaptive_edge_backtest_parameters.py tests/engines/snapback/test_intraday.py \
  tests/api/test_kite_history_boundaries.py
python -m pytest -q tests/api/test_unified_backtest_api.py -k 'not truedata and not ema_provider_mismatch and not ema_unified_backtest'
python -m pytest tests/ -q --tb=short
```

From the frontend using the CI Node 22 version:

```bash
npm ci --silent
npx tsc --noEmit
VITE_API_BASE_URL=http://localhost:8000 npm run build
npm run media:styles
VITE_API_BASE_URL=http://localhost:8000 npx vitest run --coverage=false
npx vitest run src/components/backtest/__tests__/UnifiedBacktestPane.test.tsx \
  src/components/kite/__tests__/PriceRulesPanel.test.tsx
```

## Verification packages

| Package | Remaining acceptance |
|---|---|
| E1 | Full authenticated checkout, backend and frontend regression, baseline failure classification, schema inventory and environment parity. Connector verified the exact combined Git tree. |
| E2 | Exercise Gamma, Intraday and Adaptive Edge integration from durable exit identity through ledger, inventory and protection under partial fills, restart and late evidence. |
| E3 | Verify account bindings, full funding and risk policies, final authority, crash recovery and broker-state reconciliation. Targeted reservation and projection version interleavings pass. |
| E4 | Authenticated provider entitlement, exact instrument and session replay, historical contract and fees, and independent result accounting. Targeted causality and validation pass. |
| E5 | Backend owner and revision workflows, full desktop and mobile verification, and live Arc To-do reconciliation. Focused component coverage passes for numeric input, disabled scopes and draft Price Rules editing. |
| E6 | Frozen matched datasets, walk-forward, untouched holdouts and forward paper results before comparing measured economics. |

Full checkout is blocked here by missing private Git credentials and the exhausted cloud runner wallet. Historical candidate CI reports failures. One retried backend job exposes no steps and its logs return `BlobNotFound`. The CI failure cause remains unknown. No broker writes or production changes were performed. Zero canonical records, zero complete packages and zero readiness gates are verified closed.

## Canonical worklist

| Record | Workstream | Priority | Domain | Candidate status |
|---|---|---|---|---|
| ARC-RCA-005 | W0 | P0 | API test contract | #830 integrated. Provider, route and operator acceptance pending. |
| ARC-RCA-058 | W0 | P0 | Promotion governance | Open. No new targeted verification. |
| ARC-RCA-010 | W0 | P1 | Scope and eligibility | Open. No new targeted verification. |
| ARC-RCA-059 | W0 | P1 | Mode coverage | CV-53/54 request boundary checked. Exact options, session and economic acceptance pending. |
| ARC-RCA-012 | W1 | P0 | Execution and user losses | CV-61 targeted resolver checks pass. Caller, durable ledger and recovery verification pending. |
| ARC-RCA-049 | W1 | P0 | Gamma admission | #833 integrated. Evidence package pending. |
| ARC-RCA-050 | W1 | P0 | Gamma risk sizing | CV-61 targeted resolver checks pass. Caller, durable ledger and recovery verification pending. |
| ARC-RCA-030 | W1 | P1 | SuperTrend calibration close | Open. No new targeted verification. |
| ARC-RCA-038 | W1 | P1 | Calibration isolation | Open. No new targeted verification. |
| ARC-RCA-060 | W1 | P1 | Inferred calibration fill | #833 integrated. Evidence package pending. |
| ARC-RCA-043 | W1 | P2 | Risk attestation | Open. No new targeted verification. |
| ARC-RCA-041 | W1 | P3 | Precheck identity | CV-61 targeted resolver checks pass. Caller, durable ledger and recovery verification pending. |
| ARC-RCA-028 | W2 | P0 | Snapback day controls | #831 integrated. Evidence package pending. |
| ARC-RCA-029 | W2 | P0 | Snapback risk cap | #831 integrated. Evidence package pending. |
| ARC-RCA-031 | W2 | P0 | Simulation equity | Open. No new targeted verification. |
| ARC-RCA-033 | W2 | P0 | Fill-envelope risk | Strict backtest request tests pass. Fill-projection capital handoff also verified with isolated SQLite. Full risk and operator acceptance pending. |
| ARC-RCA-034 | W2 | P0 | Manual daily loss | #833 integrated. Evidence package pending. |
| ARC-RCA-037 | W2 | P0 | Simulation risk parity | Open. No new targeted verification. |
| ARC-RCA-056 | W2 | P0 | Unified capital and margin | Strict backtest request tests pass. Fill-projection capital handoff also verified with isolated SQLite. Full risk and operator acceptance pending. |
| ARC-RCA-061 | W2 | P0 | Cross-day loss and cooldown | #831 integrated. Evidence package pending. |
| ARC-RCA-032 | W2 | P2 | Risk UI cap | Open. No new targeted verification. |
| ARC-RCA-053 | W2 | P2 | EMA risk units | Strict backtest request tests pass. Fill-projection capital handoff also verified with isolated SQLite. Full risk and operator acceptance pending. |
| ARC-RCA-001 | W3 | P0 | Data provenance / shared loader | #830 integrated. CV-51 Kite time bounds and completed-bar fixture tests pass. Authentic provider evidence pending. |
| ARC-RCA-002 | W3 | P0 | Instrument identity | #830 integrated. Provider, route and operator acceptance pending. |
| ARC-RCA-003 | W3 | P0 | Portfolio semantics | #830 integrated. Provider, route and operator acceptance pending. |
| ARC-RCA-004 | W3 | P0 | Provenance display | #830 integrated. Provider, route and operator acceptance pending. |
| ARC-RCA-015 | W3 | P0 | Same-bar ordering | #831 integrated. Evidence package pending. |
| ARC-RCA-016 | W3 | P0 | Trailing chronology | #831 integrated. Evidence package pending. |
| ARC-RCA-017 | W3 | P0 | Tranche accounting | #831 integrated. Evidence package pending. |
| ARC-RCA-018 | W3 | P0 | Equity and terminal exposure | #831 integrated. Evidence package pending. |
| ARC-RCA-019 | W3 | P0 | Fabricated volume | Causal signal and missing-volume tests pass. Provider volume capability and full research validation pending. |
| ARC-RCA-020 | W3 | P0 | Inferred timestamps | CV-28/29 signal causality checks pass. Provider semantics, inferred input removal and live parity pending. |
| ARC-RCA-007 | W3 | P1 | Signal definitions and parity | CV-28/29 signal causality checks pass. Provider semantics, inferred input removal and live parity pending. |
| ARC-RCA-008 | W3 | P1 | Determinism | Open. No new targeted verification. |
| ARC-RCA-009 | W3 | P1 | Provider diagnostics | #830 integrated. Provider, route and operator acceptance pending. |
| ARC-RCA-013 | W3 | P1 | Modelled options | CV-53/54 request boundary checked. Exact options, session and economic acceptance pending. |
| ARC-RCA-021 | W3 | P1 | CAGR | Open. No new targeted verification. |
| ARC-RCA-022 | W3 | P1 | Risk statistics | #831 integrated. Evidence package pending. |
| ARC-RCA-023 | W3 | P1 | MAE/MFE | #831 integrated. Evidence package pending. |
| ARC-RCA-024 | W3 | P1 | Unequal comparison costs | CV-53/54 request boundary checked. Exact options, session and economic acceptance pending. |
| ARC-RCA-057 | W3 | P1 | Monte Carlo drawdown and dependence | #831 integrated. Evidence package pending. |
| ARC-RCA-006 | W4 | P1 | Research catalog | Open. No new targeted verification. |
| ARC-RCA-011 | W4 | P1 | Authoring | Open. No new targeted verification. |
| ARC-RCA-036 | W4 | P1 | Entry refusals | Open. No new targeted verification. |
| ARC-RCA-040 | W4 | P1 | Preset overwrite | Open. No new targeted verification. |
| ARC-RCA-044 | W4 | P1 | Unbound scalp knobs | Open. No new targeted verification. |
| ARC-RCA-045 | W4 | P1 | ADX configuration | Open. No new targeted verification. |
| ARC-RCA-046 | W4 | P1 | Unsupported live settings | Open. No new targeted verification. |
| ARC-RCA-055 | W4 | P1 | Price Rules edit | #833 integrated. 13 UI contract tests pass. Runtime owner and revision acceptance pending. |
| ARC-RCA-014 | W4 | P2 | Duplicate run UI | Single Run and invalid configuration refusal verified by component tests. Full operator acceptance pending. |
| ARC-RCA-039 | W4 | P2 | Simulation alerts | Open. No new targeted verification. |
| ARC-RCA-042 | W4 | P2 | Heuristic score | Open. No new targeted verification. |
| ARC-RCA-047 | W4 | P2 | Mode default/documentation | Open. No new targeted verification. |
| ARC-RCA-051 | W4 | P2 | Gamma diagnostics | Open. No new targeted verification. |
| ARC-RCA-035 | W4 | P3 | Documentation drift | Open. No new targeted verification. |
| ARC-RCA-048 | W4 | P3 | Gamma settings labels | Open. No new targeted verification. |
| ARC-RCA-054 | W4 | P3 | Snapback backup test | Open. No new targeted verification. |
| ARC-RCA-025 | W5 | P1 | SuperTrend economic evidence | Authentic holdout and forward paper evidence unavailable. |
| ARC-RCA-026 | W5 | P1 | Adaptive Edge economic evidence | Authentic holdout and forward paper evidence unavailable. |
| ARC-RCA-027 | W5 | P1 | Snapback swing economic evidence | Authentic holdout and forward paper evidence unavailable. |
| ARC-RCA-052 | W5 | P1 | EMA economic disclosure | Authentic holdout and forward paper evidence unavailable. |

## Original candidate inventory

The combined Git commit has the original 30 disjoint implementation paths below and one deferred work-record path. Verified Git blob SHA and mode against each candidate tree and compared the full resulting tree with main.

### PR #830

- `backend/app/api/v1/endpoints/backtest.py`
- `backend/tests/api/test_unified_backtest_api.py`
- `frontend/src/components/backtest/UnifiedBacktestPane.tsx`

### PR #831

- `backend/app/engines/backtest/unified_engine.py`
- `backend/app/engines/snapback/intraday.py`
- `backend/app/engines/snapback/lanes.py`
- `backend/app/schemas/backtest.py`
- `backend/app/services/snapback_dispatcher.py`
- `backend/app/services/snapback_readiness.py`
- `backend/tests/engines/snapback/test_intraday.py`
- `backend/tests/engines/test_unified_backtest.py`
- `backend/tests/unit/test_snapback_scalp_day_limits.py`
- `frontend/src/components/SnapbackScalpSettings.tsx`
- `frontend/src/types/backtest.ts`

### PR #833

- `backend/app/api/v1/endpoints/price_rules.py`
- `backend/app/engines/sterling_kite_engine/schemas.py`
- `backend/app/services/gamma_move_runner.py`
- `backend/app/services/kite_engine/backtest.py`
- `backend/app/services/kite_engine/backtest_service.py`
- `backend/app/services/kite_engine/service.py`
- `backend/app/services/kite_engine/sizing.py`
- `backend/app/services/price_rules.py`
- `backend/tests/engines/sterling_kite_engine/test_backtest.py`
- `backend/tests/services/test_backtest_service.py`
- `backend/tests/services/test_price_rules.py`
- `backend/tests/unit/test_arc_strategy_admission.py`
- `frontend/src/components/kite/BacktestPane.tsx`
- `frontend/src/components/kite/PriceRulesPanel.tsx`
- `frontend/src/components/kite/__tests__/PriceRulesPanel.test.tsx`
- `frontend/src/types/kiteEngine.ts`

## Current 26 November reconciliation

Exact candidate `933dc59b`: full backend 15011 passed/30 skipped, frontend4098 passed, typecheck/build passed, Chromium18 + WebKit18, both actual container builds/runtime smoke passed. Existing host migrated to encrypted card with original machine installation retained; current installed backend remains da354780, frontend c8c30e39. Seven local source criteria (003/014/021/022/048/054/057) now have immutable byte/nodeid/hash receipts, not full dossier or runtime VERIFIED closure. CI/CD and independent review waived by user. Full formal0/61 and economic0/4 re-evaluated; current four economic assessments INCONCLUSIVE because authoritative forward/native provenance is absent. Latest user excludes Arc deployment; no candidate promotion is claimed. See [current continuation](../2026-11-26/arc-engineering-continuation.md#verified-card-cutover-and-exact-source-container-checks) and `arc-card-cutover/` receipts. Old failures and unavailable-check descriptions above are retained as historical checkpoints.
