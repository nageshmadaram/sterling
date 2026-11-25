# Arc acceptance closure register — 26 November 2026 IST

Evidence checkpoint: `282c030182357248601acfedb60a11ea6f553070` before this additive acceptance-contract change. Draft PR [#861](https://github.com/nageshmadaram/sterling/pull/861). This register reconciles all 61 canonical records with their original acceptance criteria. It is not the runtime AcceptanceRegister, and must never be imported as VERIFIED claims. 57 engineering records have candidate or test evidence; 4 economic records have historical diagnoses but no current economic acceptance. None is certified closed. No independent reviewer or host/broker receipts are asserted.

## Economic acceptance

| Record | Historical observation (not current performance) | Required next evidence | Verdict |
|---|---|---|---|
| 025 SuperTrend | 0/60 net-positive tested long-option OOS configurations; October underlying sweep is not option-premium evidence | Exact native replay on frozen real premium/quote and contract data; independent holdouts and authoritative forward outcomes | BLOCKED |
| 026 Adaptive Edge | F102 price/volume/OI accuracy .5484 vs .5601 majority; order-flow accuracy .7068 vs .7912; zero directional calls in both | Native premium target-before-stop labels, causal features, purged/embargoed calibration and independent forward data | BLOCKED |
| 027 Snapback swing | 198 modelled OOS trades, 77 distinct entry dates, 13.05% drawdown; no authoritative sample established | Frozen swing ledger, genuine executable quotes/fees, full-session MTM and separate authoritative outcomes | BLOCKED |
| 052 EMA Trend | Oct 17 functional validation report explicitly did not accept a market dataset | Separate four-mode native replay and observed forward paper ledger, fees, corporate actions, data and config hashes | BLOCKED |

Each lane independently must satisfy the declared 60 complete sessions / 300 authoritative completed trades / >=95% confidence / positive baseline, 2x and 3x costs and excluding best 1% / <=10% MTM drawdown / >=95% coverage / zero unresolved exposure / frozen exact identity. No alternative design is registered. Negative results are retained; a failed lane is not relabelled a successful lane. Genuine negative findings may justify an explicit independently reviewed rejection rather than economic promotion.

Historical sources: [SuperTrend mode sweep](../../operations/supertrend_mode_sweep_2026-10-22.json), [Adaptive Edge F102](../../strategy/adaptive-edge/F102_CALIBRATION_RESULT.md), [Snapback research restatement](../../evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md), [EMA Trend validation](../../strategy/ema-trend/VALIDATION_REPORT.md), [promotion policy](../../evidence/PROMOTION_POLICY.md).

## Formal issue closure — exact criteria from canonical dossiers

| Record | Acceptance criterion | Disposition |
|---|---|---|
| ARC-RCA-001 — Data provenance / shared loader | Reject missing provider history without generating real-market P&L. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-002 — Instrument identity | Exact instrument token or typed failure; SBIN must never replay NIFTY. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-003 — Portfolio semantics | Per-instrument ledger and aggregate exposure; otherwise unsupported. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-004 — Provenance display | No REAL DATA claim before provider verification. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-005 — API test contract | Offline/wrong symbol negative tests; no fabricated result. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-006 — Research catalog | Truthful mode-specific capabilities and unsupported reasons. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-007 — Signal definitions and parity | Versioned math, golden vectors and explicit surrogate models; separately test indicator averaging. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-008 — Determinism | Stable local seed, synthetic demo segregation. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-009 — Provider diagnostics | Typed, redacted provider errors; no silent fallback. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-010 — Scope and eligibility | Match current release policy to UI; verify simulated and advisory restrictions. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-011 — Authoring | Reproduce create/edit/save/activate; owner, revision, CAS and readback. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-012 — Execution and user losses | Join signal, refusal, intent, fill, stop, exit, costs and broker ledger; unknown cause. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-013 — Modelled options | Separate theoretical premium results; exact contract/bid-ask/fees for authoritative fills. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-014 — Duplicate run UI | One obvious action and in-flight dedup. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-015 — Same-bar ordering | Adverse-first or uncertainty/tick evidence; test both trajectories. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-016 — Trailing chronology | Next eligible bar or ordered tick application. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-017 — Tranche accounting | Independent quantities, fees, realized cash and MTM. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-018 — Equity and terminal exposure | Full MTM, starting equity and explicit open position at test end. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-019 — Fabricated volume | No volume-dependent signals without authentic volume. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-020 — Inferred timestamps | Exact timezone, exchange sessions and chronology. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-021 — CAGR | True elapsed calendar dates, no out-of-scope df. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-022 — Risk statistics | Correct sample frequency; undefined ratios not sentinels. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-023 — MAE/MFE | Excursions limited to actual exposure. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-024 — Unequal comparison costs | Equal V1/V2 friction or separately justified measured fill improvement. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-025 — SuperTrend economic evidence | Revalidate tested wrapper on genuine historical premiums and frozen holdout. | BLOCKED — authentic current economic evidence |
| ARC-RCA-026 — Adaptive Edge economic evidence | F102 zero directional calls; preserve gate, test authentic labels/features. | BLOCKED — authentic current economic evidence |
| ARC-RCA-027 — Snapback swing economic evidence | 198 modelled trades/13.05% DD insufficient for policy; separate lanes. | BLOCKED — authentic current economic evidence |
| ARC-RCA-028 — Snapback day controls | New dispatcher calls scalp_day_blockers; seven same-day/boundary tests pass; two cross-day tests fail. Trace all downstream controls and recovery. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-029 — Snapback risk cap | Shared MAX_RISK_PCT now used in backend; verify UI, effective capital and admission. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-030 — SuperTrend calibration close | Journal close invokes record_calibration; prove crash-safe exactly-once and partial-fill reconciliation. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-031 — Simulation equity | Multi-day loss carry, equity and breaker tests. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-032 — Risk UI cap | Current frontend bounds vs backend; honest normalization. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-033 — Fill-envelope risk | Effective allocated risk and INR cap at actual fill limit. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-034 — Manual daily loss | Open MTM threshold with separate account guard verification. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-035 — Documentation drift | Reconcile current sweep and sim kill-switch semantics. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-036 — Entry refusals | Read flags and account state; do not bypass intended protections. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-037 — Simulation risk parity | Same effective risk, unknown equity fail-safe and zero real egress. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-038 — Calibration isolation | Test tenant and simulation/live segregation. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-039 — Simulation alerts | Rerun historical tests with isolated fixture DB. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-040 — Preset overwrite | Preview complete diff and CAS rollback. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-041 — Precheck identity | Trace uid/account through all authorization checks. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-042 — Heuristic score | Do not imply calibrated probability without evidence. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-043 — Risk attestation | Independent constraints vs self-issued approval. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-044 — Unbound scalp knobs | Flip PCR/OI/VWAP switches in causal fixtures. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-045 — ADX configuration | Boundary 24/25/40 under both toggle states. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-046 — Unsupported live settings | Explicit capability rejection before activation. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-047 — Mode default/documentation | Separate expiry, timeframe and settings by lane. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-048 — Gamma settings labels | Trader-readable labels. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-049 — Gamma admission | Verify full downstream holiday, bid/ask spread, quote age and session gates. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-050 — Gamma risk sizing | Actual stop × quantity risk and costs within allocation. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-051 — Gamma diagnostics | Consistent arm/board refusal reason. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-052 — EMA economic disclosure | Measured negative/insufficient sample; current exact modes unknown. | BLOCKED — authentic current economic evidence |
| ARC-RCA-053 — EMA risk units | Percent/fraction round trip and boundaries. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-054 — Snapback backup test | Rerun fixture failure; retain fail-closed behavior. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-055 — Price Rules edit | Router has create, command, exit; no edit route. Verify immutable-plan versus versioned edit contract. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-056 — Unified capital and margin | Entry lot quantity lacks funding/margin reservation at inspected entry path. Test insufficient capital and gaps. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-057 — Monte Carlo drawdown and dependence | Five -10 losses on 100: reported 44.44% vs 50%. Include opening equity; block/cluster resampling or qualify IID. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-058 — Promotion governance | Owner waiver documented; current Snapback AUTO has promotion gate unless sim/waiver flag. Read actual flags. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-059 — Mode coverage | Registry declares five horizons each for Snapback and SuperTrend; map every mode independently. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-060 — Inferred calibration fill | Missing stop fill uses stop level; 4 isolated price tests pass intended mechanism; do not count inferred fill as authoritative. | OPEN — candidate evidence only; independent exact-head acceptance pending |
| ARC-RCA-061 — Cross-day loss and cooldown | Prior-day opened, today closed non-swing position omitted by opening-date filter; 2 failed acceptance tests. Separate open-date trade count from close-date realized P&L/cooldown; trace wider account controls. | OPEN — candidate evidence only; independent exact-head acceptance pending |

## Required closure order

1. E1: authenticated disposable checkout, full locked dependency backend/frontend tests and builds, classify actual failures; retain complete logs and exact candidate SHA. Existing CI six failures at 282c0301; cloud test box hibernated, no runner steps/usable logs or authenticated checkout established.
2. E2/E3: exact-commit integration for all execution, risk, recovery, inventory and safety cases, migrations and authenticated read-only account reconciliation.
3. E4/E5: provider-specific genuine data and replay identity, authenticated authoring/tenant and device acceptance; no inferred runtime state.
4. E6: use authentic frozen datasets and the policy above; record results separately, including refusal or failure. No fake evidence, no gate waiver, no live trading.
5. Independently review each dossier against attached immutable results; record accepted, rejected or blocked with exact scope, source SHA and evidence hash. No self-certification. Do not merge or deploy without separately authorized release approval.

Coverage: 57/61 candidate records; 0/61 formal closure; 0/4 economic acceptance; 0/6 evidence packages; 0/10 Arc platform gates. These are counts of accepted evidence, not an estimate of profitability.

## 26 November historical artifact reconciliation

Read exact candidate f0235b96e376da1c824bac22e92c461da4b57bed. Repository recursive tree returned 5931 entries, not truncated. Artifact inventory includes research aggregates and historical diagnostic exports; no current exact-head authoritative economic dataset was established by this inspection. This does not assert that the operator's local data stores are empty.

| Source artifact | Git blob | Reconciled observation |
|---|---|---|
| docs/operations/supertrend_mode_sweep_2026-10-22.json | 09f675879ced2309b5ad27873e39a666085d8b61 | All five selected configurations rejected; OOS mean bps ultra -2.96 (985 trades), scalp -1.47 (250), intraday -4.82 (85), overnight -13.79 (24), swing -22.41 (24). Each saved all list contains 10 rows, not the entire declared 32-trial sweep. Underlying study, not genuine option execution evidence. |
| backend/study/adaptive_edge/out/F102_CALIBRATION.json | df2c37fc827db73fbc9645cbbb3e46eec4770db0 | Four stored fold accuracies average .548375; sum of directional calls 0; reported aggregate majority baseline .5601379365. |
| backend/study/adaptive_edge/out/F102_ORDERFLOW.json | ce2f58a8c1f4cdf1821d2684226166dd9993d73d | One fold, accuracy .7067669173 vs recorded aggregate baseline .7911658654; zero directional calls. |
| backend/artifacts/snapback_forward/2026-09-16/authoritative_gate.json | e5917f2c08f10d203d4774f2c104a455db40ab1c | INCONCLUSIVE; zero complete sessions and completed trades, older runtime d277fc53; no new current-scope evidence. |
| backend/artifacts/snapback_forward/2026-09-16/trades.csv | d5bbf77ac462042e9ab0b017304636a796685716 | Header only. |
| backend/artifacts/snapback_forward/2026-09-16/daily_mtm.csv | ddd6fb8b965de0e1fd0a569fa63a9c7428806d50 | Header only. |
| docs/operations/ema_modes_backtest_2026-10-22_fee3bps.json | 4e9d835dbb849495c13d99c479a2b663342d269a | Independently aggregated 50 symbol/mode rows; all five trade totals and rounded net sums match published summary. |

EMA historical mode detail (not forward evidence; overnight is an older report category, not an assertion of current mode support):

| Mode | Trades | Net INR | COST_BUDGET_EXCEEDED | OUTSIDE_ENTRY_WINDOW | Tested symbol-bars |
|---|---:|---:|---:|---:|---:|
| Swing | 0 | 0 | 0 | 0 | 150 |
| Overnight | 25 | -15430.90 | 8 | 14 | 26370 |
| Intraday | 1 | -1545.40 | 80 | 11 | 63728 |
| Scalping | 0 | 0 | 174 | 39 | 163595 |
| Ultra-scalping | 0 | 0 | 122 | 14 | 293196 |

No market backtest rerun, no new fills, no independent reviewer attestation and no formal closure. The calculations above are read-only arithmetic over retrieved historical JSON, not proof of the original market data or improved economics. The appropriate next step is a frozen native challenger study using authenticated real data, preserving all historical failures and risk rules. CI at f0235b96: six failed workflows; four queried runs (45682807145, 45682807202, 45682807182, 45682807234) returned no artifacts, CI job steps unavailable; logs for Python 3.13 job 139447462424 and Vitest job 139447461992 returned 404 BlobNotFound. No actionable integrated failure evidence. No production changes or paid activation. Acceptance unchanged: 0/4 economics, 0/61 formal.


## 26 November — executed repository acceptance-evidence test module

Exact source checkpoint: `2780a0e9185e97a6926a3d0109726e812d0da7ee`. Reconstructed a disposable Python source slice using GitHub file reads, then verified all four local files with `git hash-object` before execution. All matched:

| Repository file | Git blob SHA-1 |
|---|---|
| backend/app/core/state_paths.py | 3ccaabcca600cb27b1b9cc5984ddc757f27da752 |
| backend/app/core/acceptance_evidence.py | 2fba0f3adc5fe73c580593c510653630df359e92 |
| backend/app/core/economic_acceptance.py | 3bba7c9cd33ad7ce0f34bab166227affa7838c84 |
| backend/tests/unit/test_acceptance_evidence.py | a10f49bab5c8c4acad95f13f7db2f6c550eaa57e |

Command in the isolated slice, with only the four files, test renamed to tests/test_acceptance_evidence.py, no repository conftest or package initialization, environment cleared, PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, STERLING_STATE_ROOT set to disposable directory and PYTHONPATH to slice:

```bash
python -m pytest -q -p no:cacheprovider tests/test_acceptance_evidence.py
```

Python 3.13.5, SQLite 3.46.1, pytest 9.0.2. Actual result: 54 passed in 0.27s, no failures. Exact captured log retained in [arc-acceptance-evidence-pytest.log](arc-acceptance-evidence-pytest.log), SHA-256 32153e6e43e57a505bdfba77db1c41eb97e9ded34d6a5c1cc6fff1bf67696590. The real module exercises temporary SQLite, concurrent appends, tampering, sealed artifacts, expiry and policy receipts. Synthetic positive economic fixtures are not authentic profitability results. No mocked module dependencies were needed for this source slice. This is additional component evidence, not a full repository test or independent acceptance signature. No production state accessed.

Current six workflows on 2780a0e9 failed; CI run 45683192671 reports Python 3.12 failed, Python 3.13 cancelled, Vitest and type check failed, no job steps supplied. Three queried runs (45683192671, 45683192625, 45683192620) supplied no artifacts. Cloud box hibernated. Full integration and authentic economic data still blocked. 0/61 formal acceptance, 0/4 economic acceptance; no changes to release authority or strategy parameters.


## 26 November — executed repository settlement suite

At `358f67a31569fc4aaf31658ad3cf78fddcd4c283`, reconstructed the actual settlement module and its original unit test file; both local git hash-object values matched remote blobs: backend/app/services/kite_engine/settlement.py 5fae50b42d4f4138ed24796e8f50ccae949d029d and backend/tests/unit/test_settled_inventory.py fb37b093742f8f77a5287f395bd00029995e1d82. Ran `PYTHONPATH="$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -p no:cacheprovider tests/test_settled_inventory.py` in a disposable two-file namespace-package slice (test relocated, no full repository conftest). Actual result: 31 passed in 0.04s. Python 3.13.5, pytest 9.0.2, SQLite 3.46.1. Captured log [arc-settlement-pytest.log](arc-settlement-pytest.log), SHA-256 0d81697a9a20b3cb814b0943f3776090dda0b0dec47c06d3eb7f35883a3d4c06. No mocked module dependencies. Settlement tests cover signed quantity bounds, encumbered/T+1 holdings, duplicate and foreign exchange rows, and valid local authorization timestamps. Combined with previous actual acceptance-evidence suite: 85 passed across two disjoint test modules. No independent reviewer or complete broker lifecycle evidence; no issue formally closed. Release-entry authority integration suite not run in this slice. Six latest Actions workflows on 358f67a3 failed; no new economic evidence. No production changes or gate bypass.


## 26 November — release authority repository component tests

At `4047580143ddf0c501315d75e163097edb22e4af`, executed 23 original repository test cases from test_release_entry_authority.py using a disposable namespace-package source slice and actual SQLite acceptance register. Source sections reconstructed and compared against remote exact content length/FNV-1a: release_entry_authority.py from future import through entry_refusal inclusive (10987 characters / 48fc0789); test_release_entry_authority.py imports and component tests excluding the four execution-engine integration functions (8576 / 53928d3d); live_minimum.py from future import through configured_envelope (3990 / c4bf0e5f). Full-file git hash-object matches for release_scope.py 5c5c03cff1693716a0b6d3bf1325023aa0866ea1, state_paths.py 3ccaabcca600cb27b1b9cc5984ddc757f27da752, acceptance_evidence.py 2fba0f3adc5fe73c580593c510653630df359e92, economic_acceptance.py 3bba7c9cd33ad7ce0f34bab166227affa7838c84, and shared test_acceptance_evidence.py a10f49bab5c8c4acad95f13f7db2f6c550eaa57e. No substituted implementation logic in exercised functions. Existing test monkeypatches isolate server scope on two refusal tests. No repository conftest, no full dependency environment, no broker access. Environment cleared; disposable HOME and STERLING_STATE_ROOT; PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 and PYTHONPATH set to slice. Ran python -m pytest -q -p no:cacheprovider tests/unit/test_release_entry_authority.py in the slice. Actual result 23 passed in 0.84s. Captured log [arc-release-authority-pytest.log](arc-release-authority-pytest.log), SHA-256 c3ec9a17ec75fe09109eca89773a9cb2654e6e4c1da340f50457e45a9c82e558. Earlier 21 passed / 2 deselected initial run superseded, not added to totals. The four omitted integration tests are master-entry halt, pre-reservation release rejection, transport-wait revocation, and verified reduction. They remain unexecuted. Combined disjoint repository component cases: 108 (54 acceptance evidence, 31 settlement, 23 release authority); not full regression. Six latest workflows on 40475801 failed; CI run 45684203034 has no supplied steps. Cloud box hibernated. No current authentic economic or independent reviewer evidence; 0/4 economic and 0/61 formal acceptance. No production state, risk limits or release permissions changed.


## 26 November — live-minimum risk-envelope component regression (ARC-RCA-043/056)

At `3b2272e76d0eabd75162f73d7afedab83f2ab21b`, reconstructed full live_minimum.py and test_live_minimum.py. Original files matched Git blob SHA-1 569eec5154169f9ca5fe402af3694b25725ed177 and ade2525b1e9b6e86e6a32702d78578b501268522. Original repository suite: 46 passed in 0.06s. Added 33 repository cases (14 nonboolean readiness combinations, 18 malformed evidence combinations and one valid uncapped lot case); same expanded test file against baseline: 47 passed, 32 failed in 0.23s. Replacement: 79 passed in 0.08s. Expected locally tested Git blobs: 107a02b1b0ece4329306189233ec072fe03e0890 and 2fcbf5b3dbf8125bcdbf4414e021c4c7f2739b85. Python 3.13.5, pytest 9.0.2, disposable two-file namespace slice without repository conftest, cleared environment. Command python -m pytest -q -p no:cacheprovider tests/test_live_minimum.py. Captured final stdout SHA-256 7e23a510223df354fd0c41a5cbfb02d358032d3010a45b9738326366d83b533c. Baseline expanded stdout+stderr SHA-256 3b82b5db7136cfb06e061397ccaa285b8e2533019a0705b4aa7d88cfdeb6d59e. Finite numeric overflow refuses, strict booleans for readiness/averaging, nonnegative integer unresolved exposure, finite remaining loss, positive bounded integer quantity even when lot cap disabled, valid integer lot cap/size. Existing explicit uncapped lot semantics preserved. Production evaluate_entry passes require_system_state=False and relies on upstream supervisor; this suite does not verify that supervisor or service adapters. No changes to configured risk limits, release permissions or live transport. Combined disjoint component cases 187 (108 prior +79 current), not integrated regression. Six Actions workflows at 3b2272e7 failed; no independent reviewer or authentic economic evidence. 0/4 economics, 0/61 formal closure.


## 26 November — executed live-minimum capital-commitment adapter regression (ARC-RCA-043/056)

At `65d33c857ae59ba1e9f9ce17cf421a0892a2c694`, extracted the exact _order_value function from live_minimum_gate.py (703 characters, FNV-1a 2bdd0c70; full file blob a13b6ddadb09cca7b0ca319866012c0a82f1d62f). Executed original and replacement in an isolated Python harness with SimpleNamespace request inputs, stdlib math and Any. Before 5/22 passed, 17 failed; after 22/22 passed. Replacement 833 characters, FNV-1a 1faac6b9. Cases covered valid approval and absent-approval priced fallback; zero, negative, boolean, NaN, infinite, string and overflowing approval; malformed, noninteger and out-of-range quantities; boolean, nonfinite and string fallback prices; notional overflow. Supplied invalid approval cannot be replaced by fallback notional; exact positive integer quantity and finite positive capital are required. Added the same 22 parameterized repository tests in test_live_minimum_lot_size.py. The repository test file itself was not executed in this turn; these are additional isolated function checks, not added to the prior 187 executed repository cases. _unit_price, evaluate_entry and full adapter integration remain outstanding, including upstream type validation and inventory/averaging-down identity. No assertion that downstream gates would have accepted an invalid order. No production, risk-limit or release-permission changes. Six workflows on 65d33c85 failed; economic acceptance 0/4, formal acceptance 0/61 unchanged.


## 26 November — averaging-down inventory identity regression (ARC-RCA-043/056)

At `f4592ecf1f97d4951245fb7975893ea35e2d20c6`, extracted exact _averaging_down (817 characters, FNV-1a fd71704c) and executed it in local Python with Mapping, Any, math and SimpleNamespace request inputs. Baseline 8/29 passed, 21 failed; replacement 1831 characters / 12b525e7 passed all 29. New regression cases cover correct long/short, flat and opposite-side classifications, malformed side or rows, duplicate symbols, exchange collisions, missing reconciliation evidence, signed quantity overflow, bool/fractional quantities and invalid price/cost. Some baseline mismatches already refused as averaging down (True rather than UNKNOWN); not all were authorization bypasses. Others incorrectly returned False or raised. Verified strict DB inventory reader selects exchange and reconciliation_required but kite_inventory primary key is (account_id, uid, symbol), and product is absent. This patch conservatively refuses same-symbol exchange collisions, not a schema migration or proof of product-level identity. Added matching 29 repository cases; only extracted function harness executed, not full pytest. Upstream _unit_price coercion, source freshness and complete adapter execution still require validation. Six Actions workflows on f4592ecf failed. No production state, risk-limit or release-permission changes. 187 prior component cases unchanged; 22 prior isolated capital checks and 29 new isolated averaging-down checks separately reported. Economic acceptance 0/4; formal closure 0/61.


## 26 November — unit-price evidence regression (ARC-RCA-043/056)

At `d2fe0e5d00746e50ef4657a4d7801422b5dc0d91`, retrieved _unit_price (566 characters / FNV-1a 6ed84aed) and independently executed its exact source in Python with SimpleNamespace, Any, Mapping, math, and the unchanged _PRICE_KEYS tuple. Baseline 7/25 passed, 18 failed (indices 6 through 23, zero-based; two raised exceptions). Replacement 1106 characters / FNV-1a 75bc834d passed 25/25 identical cases. Added matching 25 parameterized repository cases. The full repository test file was not executed. Missing/zero prices may defer to explicit payload price fields in the existing precedence order, but malformed supplied price evidence cannot be converted or silently replaced; approved capital may be margin and is no longer divided by quantity to manufacture a unit price. This conservatively refuses same-direction additions with no explicit price when combined with _averaging_down; first entries are not affected by that classification. Explicit order or payload prices are not independently verified executable quotes, and price freshness, full adapter integration, daily-loss evidence and derived envelopes remain unverified. No risk limit, release permission, or production state changed. Six workflows on d2fe0e5d failed. Previously recorded 187 component tests and 51 isolated adapter checks not rerun; 25 newly executed isolated cases separately reported. Economic acceptance 0/4, formal closure 0/61.


## 26 November — daily-loss and derived-capital evidence regression (ARC-RCA-043/056)

At `44207575d91a805ff776d4346021a229bdb26c33`, executed the exact source slices _daily_loss (674 characters, FNV-1a 9194b7a3) and resolve_envelope (1377 / 05dd072f) in Python. The harness used an isolated live_safety module double returning the test P&L state and an equivalent dataclass for the envelope output fields; no production state or broker. Identical 42 cases before/after: daily loss 9/14 -> 14/14, derived envelope 7/28 -> 28/28, combined 16/42 -> 42/42. Replacement fingerprints 824 / d35a129c and 1789 / a7cfa4a4. Five daily-loss and 21 derived-field mismatches corrected (some were already downstream refusals, not 26 proven order bypasses). Explicit risk limits and invalid-config markers preserved; absent limits derived only from typed finite positive halt/capital and finite nonnegative inventory, deployment fraction >0 and <=100. Arithmetic applies fraction before multiplication to avoid intermediate overflow; nonfinite totals remain unknown. Added 42 matching repository cases, not run as full repository pytest. No change to actual configured risk limits. Upstream MTM freshness/account attribution, sign convention of thresholds and full adapter integration not independently certified. Six workflows on 44207575 failed. Prior 187 component cases and 76 isolated adapter cases not rerun. Economic acceptance 0/4, formal closure 0/61.


## 26 November — lot-size inventory evidence (ARC-RCA-043/056)

At `664b0d6cd2397682b59e6cac37b352792286287b`, extracted _lot_size (2353 characters, FNV-1a 2534b7c6) and executed original and replacement in Python with SimpleNamespace, async broker lookup doubles, inspect/logging and the exact quantities.py source (Git blob 54e4bcf42cd0e555f2b389c0e3425f981478d6c2, independently SHA-1 checked). Original 12/24 passed; replacement 3000 characters / babf2964 passed 24/24 identical cases. Baseline failed on missing inventory, non-list inventory, malformed row, duplicate same-symbol rows, missing exchange, unreconciled/missing/malformed reconciliation state, malformed payload and blank instrument identity; two raised AttributeError. Preserved prior broker lookup precedence and legacy payload/ledger fallback only when the broker offers no lookup. This fallback is not independent broker proof. Updated the older ledger fixture to reflect actual strict-reader fields and added the 24 matching repository cases; full pytest was not executed. Same-symbol exchange collision refuses; product identity remains absent in the ledger. evaluate_entry and upstream MTM/account attribution not tested in this harness. No configured limits, live permissions or production state changed. Six workflows on 664b0d6c failed. Prior 187 repository component and 118 adapter checks not rerun. Economic acceptance 0/4, formal closure 0/61.


## 26 November — executed MTM cache freshness regression (ARC-RCA-043/056)

At `41bb1f16ad0e905213ddc5b1c446f56b2ac4b248`, retrieved the exact _OPEN_MTM/record_open_mtm/open_mtm_inr source block (702 characters, FNV-1a cd76f762; full live_safety.py blob ee61bd864d225eb490ffcd08040123b934622435). Executed original and replacement in Python with a fixed millisecond clock and fresh namespace per case. Original 6/26 passed, 20 failed; replacement 1414 characters / 7447f1cf passed 26/26 identical cases. Invalid future or nonintegral timestamps, boolean/string/NaN/infinite/overflow marks, invalid read times, and delayed overwrite reproduced. Invalid writes now invalidate the cached mark and raise ValueError; delayed valid older observations cannot replace a newer observation. Valid zero, fresh and exact five-minute boundary remain accepted; the configured five-minute limit is unchanged. Added 26 matching repository cases in test_risk_limits.py; full repository suite not run. This is a UID-keyed cache-level fix only: account attribution remains unresolved, same-timestamp conflicts are not addressed, and broker refresh currently timestamps on response and may still manufacture a zero from malformed/incomplete books. daily_loss_state can still substitute zero when MTM is absent. Do not interpret this as end-to-end entry safety or broker certification. Six workflows on 41bb1f16 failed; no production access, limit or release permission changes. Prior 187 repository component and 142 isolated risk-adapter cases not rerun; 26 new isolated cache cases separately recorded. 0/4 economic and 0/61 formal acceptance.


## 26 November — broker position-book MTM completeness and strict refresh (ARC-RCA-043/056)

Source checkpoint `41c1e02ce80c00268da53a327c66a9536516fcdf`. Executed extracted exact original parser/refresh block (1477 characters / FNV-1a 97c755cc) and exact replacement (2841 / c9bb41bf), using unchanged cache source (1414 / 7447f1cf), Python stdlib, isolated namespaces, deterministic clock and async broker doubles. Actual Python results: parser before 5/29, after 29/29; async refresh before 1/15, after 15/15. Combined 6/44 -> 44/44. Initial async harness attempt used asyncio.run inside an active notebook loop and was discarded; corrected harness awaited the coroutines directly. Added equivalent 44 parameterized repository cases, not executed as the full repository pytest file. Strict real Kite client signature verified remotely; old refresh called non-strict, which could synthesize an empty book for missing session/data. New parser rejects non-list books, malformed rows, invalid signed quantities, invalid direct unrealised P&L or fallback mark components, and overflow rather than skipping evidence. Explicit empty list remains zero. Refresh requests strict=True when declared, refuses malformed payloads, timestamps at read start, refuses expired/superseded reads, clears invalidated cache evidence while preserving newer marks. Legacy typed test doubles without strict remain supported, not independent broker proof. No claim that 38 failed cases are 38 independent live-order bypasses. Account-keying, upstream freshness at provider, missing-MTM fallback in daily_loss_state and canonical entry integration remain open. Prior recorded component and adapter results were not independently rerun in this turn; do not treat their recorded counts as newly verified. Six workflows on 41c1e02c failed. No production or configured risk-control changes. Economic acceptance 0/4, formal closure 0/61.
