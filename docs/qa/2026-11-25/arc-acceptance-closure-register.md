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
