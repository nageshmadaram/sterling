# Sterling Arc remediation progress

The isolated branch combines main `b535eca9bbcfc840f6f421404b0b447d9b925552`, audit #829, history #830 with its two-commit owner-scope follow-up #832, risk/accounting #831 and strategy admission/Price Rules #833. The 62 unique source paths across the input change sets were checked against GitHub tree manifests. The two paths shared by #830 and #832 use their stacked versions from #832. There were no other candidate overlaps.

## Implemented in this draft

- **CV-61** Exit settlement requires an explicit integral cumulative quantity inside the acknowledged order bound, a valid terminal status and a finite positive execution price for positive fills. Order-scoped trade rows are deduplicated by trade ID. Contradictory history and trades, quantity regression, non-positive incremental value and malformed evidence leave the order unresolved. The strategy receives the order ID and any previously confirmed fill. Explicit instant-paper execution remains supported.
- **Projection funding** The existing account-level journal funding check and user/account allocation check retain holds for terminal orders with positive execution awaiting projection acknowledgement. Allocation reads holds before inventory. Temporary double counting is possible during the handoff and is conservative. The physical-account and user-allocation scopes still require runtime binding evidence. The patch does not change their policy.
- **CV-49/50** The chronology fixture explicitly funds futures without assuming leverage. An underfunded case asserts one refusal. The friction, dynamic-exit and Monte Carlo fixtures force eligible signals and require trades.

## Executed evidence and limits

| Check | Before | After | Environment |
| --- | --- | --- | --- |
| Exit settlement contract | 13 passed, 47 failed | 60 passed | Python 3.13.5, exact source module and simulation mode seam, broker doubles, minimal test shim |
| Terminal projection holds | 1 passed, 2 failed | 3 passed | Python 3.12.14, SQLite 3.53.1, repository journal and allocation guard, temporary DB with source DDL, stubbed inventory reads |
| Funded backtest fixture and coverage | Original chronology assertion failed | 5 selected cases passed | Python 3.12.14, NumPy 2.3.5, pandas 2.2.3, Pydantic 2.13.4, exact replay engine source with synthetic test inputs and a minimal test shim |

Changed Python sources and tests compiled on Python 3.13.5. These comparisons do not replace normal pytest discovery, actual provider validation, full regression or strategy performance measurements. Entry settlement remains on its existing separate code path. A validated terminal order-history snapshot can settle when the order-trades endpoint returns an empty list. A nonempty trades response must reconcile to the history quantity and average. The cumulative average comparison allows half a paisa of rounding.

## Canonical backlog

| Workstream | Canonical record IDs | Status |
| --- | --- | --- |
| W0 · Release and evidence | 005, 058, 010, 059 | CV-49 contract corrected. Full baseline, runner and release evidence open. |
| W1 · Execution | 012, 049, 050, 030, 038, 060, 043, 041 | CV-61 candidate and isolated evidence. Signed exits, recovery, full identity and projection integration open. |
| W2 · Risk | 028, 029, 031, 033, 034, 037, 056, 061, 032, 053 | Snapback candidate and pending-projection holds. Account policy and runtime funding/protection integration open. |
| W3 · Research | 001, 002, 003, 004, 015, 016, 017, 018, 019, 020, 007, 008, 009, 013, 021, 022, 023, 024, 057 | CV-26/28–31 and CV-46/48 candidates tested in isolation. CV-50 strengthened. Authentic data, execution chronology and other replay checks open. |
| W4 · Configuration and UX | 006, 011, 036, 040, 044, 045, 046, 055, 014, 039, 042, 047, 051, 035, 048, 054 | Price Rules candidate integrated. Full frontend and operator workflows open. |
| W5 · Economics | 025, 026, 027, 052 | Authentic paired replay, holdout, paper trading and interactive measured dashboard open. |

This is the implementation status for the same 61 canonical records. See the [canonical backlog](arc-prioritized-investigation-backlog.md), [candidate verification](arc-implementation-candidate-verification.md), [audit index](arc-audit-completion-and-evidence.md) and [CV-61](arc-exit-settlement-evidence-followup.md) for supplemental finding mappings. All six evidence packages and all ten readiness gates still need integrated verification.

## Commands for isolated verification

Use an authenticated disposable checkout with no live broker credentials, production database or real market access. Use Python 3.12 and 3.13 per CI and Node 22 with the committed dependency lockfiles.

```bash
python -m pip install -r backend/requirements.lock.txt
(
  cd backend
  ENVIRONMENT=test PAPER_TRADING=true REAL_PUBLIC_DATA=false python -m pytest \
    tests/services/test_exit_settlement_evidence.py \
    tests/services/test_projection_reservation.py \
    tests/unit/test_backtest_sim_alignment_20261101.py \
    tests/engines/test_arc_replay_causality.py \
    tests/engines/test_unified_backtest.py -q --tb=short
  ENVIRONMENT=test PAPER_TRADING=true REAL_PUBLIC_DATA=false python -m pytest tests/ -q --tb=short
)
(
  cd frontend
  npm ci
  npx tsc --noEmit
  npm test -- --run --coverage=false
)
```

The inspected schema includes the baseline Alembic revision `efe2cc0f2c21` and additive journal columns in `db.py`. An installed schema and migrations were not verified. The direct Git endpoint now reaches authentication, but this runner has no GitHub CLI credentials and the GitHub connector does not return the private archive. The cloud box reports insufficient machine-time credits. The #833 CI backend job’s log returned `BlobNotFound`. Its failure cause remains unknown. The live Arc To-do was unavailable. See the [pending tracking record](../../ai/pending-tracking-updates.md).

## Replay causality and comparison continuation

- CV-26/28/29: appending future positive volume cannot switch an earlier signal's volume model. Adaptive Edge uses a session VWAP when positive volume exists and an explicitly disclosed EMA fallback before that. Directional replay uses a range fallback until positive volume is observed. The 15-observation warmup applies to each signal bar. No constant volume or generated timestamps are inserted into direct unified replay. Missing and duplicate candle times are refused.
- CV-30/31: aware timestamps are evaluated in Asia/Kolkata. Existing naive timestamps are interpreted as Kolkata time for compatibility. The same resolved Adaptive Edge variant governs signals and exits. The legacy `version` name is honored, null is treated as omitted, and unknown, empty or conflicting values are refused. This does not settle the entry cutoff policy or session continuity.
- CV-46/48: Adaptive Edge's comparison route refuses another strategy before fetching candles. Single and paired replay use the same normalized symbol and lot-size lookup. The paired runs use the same master map. Historical lot-master provenance, provider coverage and per-contract dates still need validation.
- Focused before/after against repo replay sources and synthetic fixtures: 3/21 passed before and 21/21 passed after. All 30 cases in the unified backtest test file passed via the isolated test shim. Three HTTP contract checks passed in a miniature app using the exact route methods, real replay engine and stubbed authentication, rate limiting and provider history. No full app regression claim.
- Draft [PR #834](https://github.com/nageshmadaram/sterling/pull/834). First integrated commit `eadbc5d6adaaad1c7c476286edfbed2d2826f06f`. No release or live strategy activation.

## Risk evidence and strict replay configuration

- CV-59: gross exposure refuses unreadable or malformed quantities, reconciliation flags even on flat rows, invalid cost bases and nonfinite totals.
- CV-60: lot-size inputs require exact whole quantities. Missing or malformed broker lots are omitted by the Kite master lookup. An explicitly absent payload lot and the persisted integer-zero ledger sentinel retain their existing missing-evidence semantics.
- CV-55: Adaptive Edge V2 research parameters are frozen and validated against strict numeric domains. V1 refuses V2-only options. The paired comparison applies valid overrides to V2 and reports its effective settings.
- CV-45: comparison responses report a signed `trade_count_delta` (V2 minus V1). The legacy `toxic_trades_avoided` field was removed. Repository search found the old field in the engine and two tests. External consumers were not verified.
- Risk evidence isolated checks passed 29/29 after 7/29 before. Replay checks passed 37/37, the unified backtest file passed 30/30, and three miniature HTTP checks passed. Exit and projection checks passed again (60 and 3). No production orders were used.
- Draft #834's prior GitHub Actions run 45643820108 reported failed backend and frontend jobs. The step summaries were empty and both fetched logs returned `BlobNotFound`. The failure cause remains unknown.

## Intraday replay execution chronology

- CV-32: for supported intraday bar intervals, a pending entry expires if the next observed open is outside the configured exit deadline, on a different Kolkata calendar day, or separated by missing intervals. The expiry count is reported separately from funding refusals in the result notes. Daily replay retains its existing behavior. The input remains an open-labelled tape assumption; missing exchange session and provider metadata are outside the check.
- CV-33: a close-derived reversal reduces the position at the following observed open using adverse slippage. Standing stop/target gap execution takes priority. Once the position exits at the open, later bar extrema cannot change the exit or generate additional V2 tranches. A deliberately modelled end-of-data close remains separately labelled.
- First six chronology checks: 1/6 passed before, 6/6 after; two additional opening-gap and intrabar-excursion checks also passed. The full focused replay set passed 45/45 and the unified backtest file passed 30/30 in isolated harnesses. No market replay, live orders, or complete application verification.

## Causal option valuation and partial-exit integrity

CV-37 uses the most recently completed candle's ATR for standing fills and partial exit legs. Close-derived marks use completed current-bar evidence. CV-38 rejects partial exit legs with nonpositive, fractional, Boolean, non-lot-aligned or overcommitted quantities. The proxy remains modelled option pricing. Authentic option quotes, fees and economic performance are unverified.

Two option opening-gap and seven partial-leg checks produced 2 passes and 7 failures before the fix and 9 passes after. The broader focused replay set passed 54/54 and the unified backtest file passed 30/30 with the isolated test shim. Risk evidence 29/29, exit settlement 60/60, projection 3/3 and miniature HTTP 3/3 were also rechecked in isolation. No full application regression claim.

## Unified request, candle and funding validation

CV-52–54: the unified request rejects nonfinite or coercible financial inputs, unsupported contract and expiry values, and invalid explicit manual distances. An omitted distance still follows the existing default behavior. The engine revalidates unchecked request copies at its entry points. Existing EMA instrument aliases and supported modelled strike variants are retained.

CV-34/36: direct replay rejects incoherent or nonfinite OHLC, invalid volume values and invalid funding evidence. Missing volume retains the already disclosed research proxy policy. Invalid calculations raise a distinct error from valid but insufficient funding. The run fixture was corrected so synthetic OHLC contains the actual opening and closing prices.

The 14 request checks passed after 2/14 before. The seven candle checks and one funding check passed after 0/8 before. The complete focused replay set passed 76/76, the unified replay test file 30/30, and five selected funding/chronology cases passed via isolated shims. Provider identity, session coverage, and the full repository regression remain open.
