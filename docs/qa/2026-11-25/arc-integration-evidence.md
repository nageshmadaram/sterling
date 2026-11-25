# Sterling Arc integration evidence

25 November 2026. Development candidate on `integration/arc-candidates-20261125`. Every release gate requires independent evidence on an exact checkout.

## Source identities

| Source | Commit |
|---|---|
| Current main | `b535eca9bbcfc840f6f421404b0b447d9b925552` |
| Consolidated audit [#829](https://github.com/nageshmadaram/sterling/pull/829) | `d2142321be22f98482dc2750d3d792e238ae8fb3` |
| History [#830](https://github.com/nageshmadaram/sterling/pull/830) | `5ffff987fc56800630b7bdcfaf061f6c912d8709` |
| Snapback and replay [#831](https://github.com/nageshmadaram/sterling/pull/831) | `f8ef31de48c10d2f143691eeb96d9bb4c672e219` |
| Owner-scoped history [#832](https://github.com/nageshmadaram/sterling/pull/832) | `cd778cddb51099fd9be741e64831505c0bdba7de` |
| SuperTrend, Gamma and Price Rules [#833](https://github.com/nageshmadaram/sterling/pull/833) | `861c05c1fcdf63112bfc9facca635c5bb11a5e6e` |
| Combined three-candidate baseline | `47d5d01ec92df27f020d594ca241191d7c250b7c` |
| Latest tested code snapshot | `6cfb915ee92e9ccd38a450cc961f4f824b2889dc` |

Complete remote trees confirmed the original 30 implementation paths were disjoint. #832 is stacked on #830 and replaces two of those paths with their later owner-scoped versions. This branch adds follow-up fixes and verification. The [audit source](https://github.com/nageshmadaram/sterling/tree/d2142321be22f98482dc2750d3d792e238ae8fb3/docs/qa/2026-11-25) retains the primary documents, CV-01–61 follow-ups, evidence index, and original alias mappings.

## Verification results

| Verification | Result | Scope |
|---|---:|---|
| CV-61 acknowledged exit settlement | 9 passed and 28 failed before, 37 passed after | Imported resolver and simulation-mode seam. Broker responses are fixtures. The unused entry journal and the cancel capability context were isolated. |
| Positive terminal fill capital handoff | 3 new cases failed before | Imported journal and shared allocation guard. Real disposable SQLite. |
| Capital handoff and related risk regression | 12 passed, 12 deselected | Includes complete execution, partial cancellation, zero cancellation, same account under another UID, concurrent reservation attempts, exact projection versions and shared guard interleaving. |
| Causality and modeled valuation | 31 passed and 10 failed before, 41 passed after | Imported unified engine and existing plus new fixtures. |
| Configuration boundary | 2 passed and 19 failed before | New validation cases run against the previous research source. |
| Combined research and alignment | 72 passed, 3 deselected | Imported source. Three simulation hydration and lot-size alignment cases require the full application dependencies. |
| Changed backend source | 30 Git blob identities verified and compiled | All changed Python paths at the tested SHA. |

Isolated runtime used Python 3.12.14, NumPy 2.3.5, pandas 2.2.3, Pydantic 2.13.4, pytest 9.2.0 and pytest-asyncio 1.5.0. GitHub CI defines Python 3.12 and 3.13 and Node 22. The candidate leaves the repository lockfiles and database schema source unchanged. Local installation of the exact lockfile failed to resolve `alembic==1.20.0` from the available package index. The private Git remote answered but the terminal has no authenticated Git transport. The cloud runner still reports an empty machine-time wallet. The backend CI job log returned `BlobNotFound` and step retrieval returned an empty list. CI failure cause remains unknown.

## Full-checkout reproduction

Use an isolated machine with the pinned repository dependencies, disposable runtime storage and simulation fixtures.

```bash
git fetch origin main integration/arc-candidates-20261125
git worktree add --detach ../sterling-arc-qa origin/integration/arc-candidates-20261125
cd ../sterling-arc-qa
git rev-parse HEAD
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements.lock.txt
python -m compileall -q backend/app
(
  cd backend
  ENVIRONMENT=test PAPER_TRADING=true REAL_PUBLIC_DATA=false \
    pytest tests/ -q --tb=short
)
(
  cd frontend
  npm ci
  npx tsc --noEmit
  npm run build
  npx vitest run --coverage=false
)
```

Run the same suites from the recorded main and combined-candidate snapshots to classify base and integration failures. Verify migration and database identities from the disposable runtime. Consult CI job and runner metadata for failure classification.

## Evidence packages

| Package | Status | Remaining verification |
|---|---|---|
| E1 | Partial | Exactly integrated commit exists. Full backend, frontend, build and migration results require an authenticated checkout and pinned dependency access. |
| E2 | Partial | Exit observation defects corrected in isolation. Canonical signed ledger, protection, late fills, adapter precision and restart behavior need integrated verification. |
| E3 | Partial | Terminal projection retains held capital. Physical-account and owner allocation scopes remain as established in source. Actual account binding, database interruption, aggregate exposure and live-like reconciliation need integrated verification. |
| E4 | Partial | History candidates, signal causality and configuration validation are present. Provider coverage, lookback boundaries, interval/calendar matching, exact lot and dated cost provenance, and authentic replay remain open. |
| E5 | Partial | Price Rules candidate and request validation are present. Authenticated operator workflows, responsive UI, and genuine Arc To-do persistence require runtime access. |
| E6 | Open | Obtain authentic datasets, freeze configuration, run comparable walk-forward and untouched holdout evaluation, and gather forward paper-trading evidence before assigning economic results to interactive charts. |

The canonical register remains at 0 verified closures out of 61, with 0 of 10 readiness gates and 0 of 6 complete evidence packages. The original 411 targeted audit comparisons retain their original scope. The checks above use overlapping workstreams and must be interpreted individually.

## Canonical register

All entries remain open for full acceptance verification. The candidate evidence column records specific source-level progress and inherits the remaining work from the [canonical dossiers](https://github.com/nageshmadaram/sterling/tree/d2142321be22f98482dc2750d3d792e238ae8fb3/docs/qa/2026-11-25/arc-canonical-issue-dossiers.md) and [acceptance specification](https://github.com/nageshmadaram/sterling/tree/d2142321be22f98482dc2750d3d792e238ae8fb3/docs/qa/2026-11-25/arc-strategy-readiness-acceptance-spec.md).

| Workstream | Canonical ID | Priority | Finding | Candidate evidence |
|---|---|---|---|---|
| W0 | ARC-RCA-005 | P0 | API test contract | Funded regression contracts and candidate integration evidence |
| W0 | ARC-RCA-058 | P0 | Promotion governance | Open per canonical dossier |
| W0 | ARC-RCA-010 | P1 | Scope and eligibility | Open per canonical dossier |
| W0 | ARC-RCA-059 | P1 | Mode coverage | Typed Adaptive Edge replay configuration and comparison identity |
| W1 | ARC-RCA-012 | P0 | Execution and user losses | Exit evidence validation and projection capital hold |
| W1 | ARC-RCA-049 | P0 | Gamma admission | Inherited Gamma admission candidate and shared exit evidence |
| W1 | ARC-RCA-050 | P0 | Gamma risk sizing | Exit quantity, price and terminal status checks |
| W1 | ARC-RCA-030 | P1 | SuperTrend calibration close | Acknowledged exit identity retained on unresolved evidence |
| W1 | ARC-RCA-038 | P1 | Calibration isolation | Open per canonical dossier |
| W1 | ARC-RCA-060 | P1 | Inferred calibration fill | Open per canonical dossier |
| W1 | ARC-RCA-043 | P2 | Risk attestation | Open per canonical dossier |
| W1 | ARC-RCA-041 | P3 | Precheck identity | Fail-closed settlement and durable projection hold |
| W2 | ARC-RCA-028 | P0 | Snapback day controls | Open per canonical dossier |
| W2 | ARC-RCA-029 | P0 | Snapback risk cap | Open per canonical dossier |
| W2 | ARC-RCA-031 | P0 | Simulation equity | Open per canonical dossier |
| W2 | ARC-RCA-033 | P0 | Fill-envelope risk | Capital handoff and finite research settings |
| W2 | ARC-RCA-034 | P0 | Manual daily loss | Open per canonical dossier |
| W2 | ARC-RCA-037 | P0 | Simulation risk parity | Open per canonical dossier |
| W2 | ARC-RCA-056 | P0 | Unified capital and margin | Original capital hold through positive-fill projection handoff |
| W2 | ARC-RCA-061 | P0 | Cross-day loss and cooldown | Open per canonical dossier |
| W2 | ARC-RCA-032 | P2 | Risk UI cap | Open per canonical dossier |
| W2 | ARC-RCA-053 | P2 | EMA risk units | Strict monetary, lot and distance inputs at research boundary |
| W3 | ARC-RCA-001 | P0 | Data provenance / shared loader | Open per canonical dossier |
| W3 | ARC-RCA-002 | P0 | Instrument identity | Open per canonical dossier |
| W3 | ARC-RCA-003 | P0 | Portfolio semantics | Open per canonical dossier |
| W3 | ARC-RCA-004 | P0 | Provenance display | Open per canonical dossier |
| W3 | ARC-RCA-015 | P0 | Same-bar ordering | Per-bar signal warmup and preceding-bar ATR for standing exits |
| W3 | ARC-RCA-016 | P0 | Trailing chronology | Open per canonical dossier |
| W3 | ARC-RCA-017 | P0 | Tranche accounting | Partial cancellation and modeled exit valuation |
| W3 | ARC-RCA-018 | P0 | Equity and terminal exposure | Exit evidence and projection handoff |
| W3 | ARC-RCA-019 | P0 | Fabricated volume | Causal signal warmup and strict request configuration |
| W3 | ARC-RCA-020 | P0 | Inferred timestamps | Causal volume and standing exit valuation |
| W3 | ARC-RCA-007 | P1 | Signal definitions and parity | Adaptive Edge version and parameter validation |
| W3 | ARC-RCA-008 | P1 | Determinism | Open per canonical dossier |
| W3 | ARC-RCA-009 | P1 | Provider diagnostics | Open per canonical dossier |
| W3 | ARC-RCA-013 | P1 | Modelled options | Open per canonical dossier |
| W3 | ARC-RCA-021 | P1 | CAGR | Open per canonical dossier |
| W3 | ARC-RCA-022 | P1 | Risk statistics | Funded trade and Monte Carlo coverage |
| W3 | ARC-RCA-023 | P1 | MAE/MFE | Open per canonical dossier |
| W3 | ARC-RCA-024 | P1 | Unequal comparison costs | Shared version and research contract validation |
| W3 | ARC-RCA-057 | P1 | Monte Carlo drawdown and dependence | Inherited Monte Carlo drawdown candidate and funded fixture |
| W4 | ARC-RCA-006 | P1 | Research catalog | Open per canonical dossier |
| W4 | ARC-RCA-011 | P1 | Authoring | Open per canonical dossier |
| W4 | ARC-RCA-036 | P1 | Entry refusals | Open per canonical dossier |
| W4 | ARC-RCA-040 | P1 | Preset overwrite | Open per canonical dossier |
| W4 | ARC-RCA-044 | P1 | Unbound scalp knobs | Open per canonical dossier |
| W4 | ARC-RCA-045 | P1 | ADX configuration | Open per canonical dossier |
| W4 | ARC-RCA-046 | P1 | Unsupported live settings | Open per canonical dossier |
| W4 | ARC-RCA-055 | P1 | Price Rules edit | Inherited Price Rules edit candidate |
| W4 | ARC-RCA-014 | P2 | Duplicate run UI | Open per canonical dossier |
| W4 | ARC-RCA-039 | P2 | Simulation alerts | Open per canonical dossier |
| W4 | ARC-RCA-042 | P2 | Heuristic score | Open per canonical dossier |
| W4 | ARC-RCA-047 | P2 | Mode default/documentation | Open per canonical dossier |
| W4 | ARC-RCA-051 | P2 | Gamma diagnostics | Open per canonical dossier |
| W4 | ARC-RCA-035 | P3 | Documentation drift | Open per canonical dossier |
| W4 | ARC-RCA-048 | P3 | Gamma settings labels | Open per canonical dossier |
| W4 | ARC-RCA-054 | P3 | Snapback backup test | Open per canonical dossier |
| W5 | ARC-RCA-025 | P1 | SuperTrend economic evidence | Open per canonical dossier |
| W5 | ARC-RCA-026 | P1 | Adaptive Edge economic evidence | Open per canonical dossier |
| W5 | ARC-RCA-027 | P1 | Snapback swing economic evidence | Open per canonical dossier |
| W5 | ARC-RCA-052 | P1 | EMA economic disclosure | Open per canonical dossier |

## Changed paths relative to main

- `backend/app/api/v1/endpoints/backtest.py`
- `backend/app/api/v1/endpoints/price_rules.py`
- `backend/app/engines/backtest/unified_engine.py`
- `backend/app/engines/snapback/intraday.py`
- `backend/app/engines/snapback/lanes.py`
- `backend/app/engines/sterling_kite_engine/schemas.py`
- `backend/app/schemas/backtest.py`
- `backend/app/services/canonical_fill_reconciliation.py`
- `backend/app/services/gamma_move_runner.py`
- `backend/app/services/kite_engine/backtest.py`
- `backend/app/services/kite_engine/backtest_service.py`
- `backend/app/services/kite_engine/order_journal.py`
- `backend/app/services/kite_engine/service.py`
- `backend/app/services/kite_engine/sizing.py`
- `backend/app/services/price_rules.py`
- `backend/app/services/shared_risk.py`
- `backend/app/services/snapback_dispatcher.py`
- `backend/app/services/snapback_readiness.py`
- `backend/tests/api/test_unified_backtest_api.py`
- `backend/tests/engines/snapback/test_intraday.py`
- `backend/tests/engines/sterling_kite_engine/test_backtest.py`
- `backend/tests/engines/test_unified_backtest.py`
- `backend/tests/services/test_acknowledged_exit_evidence.py`
- `backend/tests/services/test_backtest_service.py`
- `backend/tests/services/test_price_rules.py`
- `backend/tests/unit/test_arc_projection_capital.py`
- `backend/tests/unit/test_arc_strategy_admission.py`
- `backend/tests/unit/test_backtest_sim_alignment_20261101.py`
- `backend/tests/unit/test_shared_risk.py`
- `backend/tests/unit/test_snapback_scalp_day_limits.py`
- `docs/ai/pending-tracking-updates.md`
- `docs/qa/2026-11-25/arc-integration-evidence.md`
- `frontend/src/components/SnapbackScalpSettings.tsx`
- `frontend/src/components/backtest/UnifiedBacktestPane.tsx`
- `frontend/src/components/kite/BacktestPane.tsx`
- `frontend/src/components/kite/PriceRulesPanel.tsx`
- `frontend/src/components/kite/__tests__/PriceRulesPanel.test.tsx`
- `frontend/src/types/backtest.ts`
- `frontend/src/types/kiteEngine.ts`
