# Arc — prioritized investigation backlog and remaining execution authority boundaries

25 November 2026. **Audit, discovery and documentation only.** Exact uploaded sterlingaudit.docx section 3 read directly (paragraphs 40–58); deliverable F section 18 requires P0–P3 prioritized investigation backlog, not implementation. Master 61 canonical records and 78 aliases preserved. All current candidate PRs #830/#831/#833 draft/unmerged; #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #830 5ffff987fc56800630b7bdcfaf061f6c912d8709. Existing CV-01–22 remain source-linked in [candidate verification](arc-implementation-candidate-verification.md) and [authority crosswalk](arc-execution-authority-risk-crosswalk.md). No executable changes or real broker actions.

## 1. Reduction, cancellation and recovery source graph

```text
Canonical REDUCE/CLOSE -> durable inventory classification
  -> reserve intent -> fresh exact broker position proof
  -> RESERVED -> SUBMITTING atomic claim
  -> account identity -> ReduceBound(exchange,symbol,side,max_qty)
  -> transport capability / rate limiter / broker write
  -> ACK or uncertain outcome -> journal / fill projection

Generic CANCEL -> SafetySupervisor(CANCEL)
  -> authenticated account and broker mode
  -> journal.find(uid, account, order_id)
  -> unresolved ENTRY only -> cancel capability
  -> ACKNOWLEDGED or UNKNOWN (not confirmed terminal fill)

Generic MODIFY -> noncanonical_broker_write_allowed
  -> blocked for real broker; paper-only amendment contract

Startup recovery -> orphan RESERVED cleanup -> inspect unresolved intents,
  pending projections, strict inventory, protection pending
  -> RECOVERY_REQUIRED if uncertain
  -> recover(client, uid) IF client supplied
     -> restore monitoring / reconcile unknown protection / repair known missing stop
     -> inspect broker order book/history -> consume_order or remain unresolved
  -> re-read local state + protection admission blocker
  -> CAS CLEAN only if no remaining detected uncertainty
```

Source anchors: [backend/app/services/execution_service.py 221-L302](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L221-L302), [backend/app/services/execution_service.py 820-L898](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L820-L898), [backend/app/services/execution_service.py 1126-L1295](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L1126-L1295), [backend/app/services/execution_service.py 1297-L1478](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L1297-L1478), [backend/app/services/execution_service.py 1479-L1607](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L1479-L1607), [backend/app/services/kite_engine/order_journal.py 186-L275](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/order_journal.py#L186-L275), [backend/app/services/kite_engine/execution_lifecycle.py 860-L970](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/execution_lifecycle.py#L860-L970), [backend/app/services/snapback_family_mode.py 164-L270](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/snapback_family_mode.py#L164-L270), [backend/app/services/exchanges/kite/client.py 610-L689](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/exchanges/kite/client.py#L610-L689), [backend/app/services/exchanges/kite/client.py 774-L795](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/exchanges/kite/client.py#L774-L795).

Confirmed protections: reserve serializes capital and immutable intent fields in SQLite; claim_submission CAS admits only a RESERVED non-quarantined row; duplicate canonical orders cannot win the same claim twice; journal acknowledgement preserves stronger prior postback state; submission_uncertain does not overwrite stronger evidence. Generic real cancellation does not authorize arbitrary EXIT/GTT cancellation. Unknown cancellation returns UNKNOWN, not confirmed CANCELLED. Generic live amendments blocked. The reduction proof is a snapshot before claim, not proof of current inventory after limiter wait. ReduceBound lacks product explicitly, though canonical request and broker proof carry product. Final pre-send callback returns immediately for non-increase; further end-to-end inventory/fence testing is required. No claim of actual duplicate order, live bypass, stale-generation failure or cross-process race.

Recovery comment "OBSERVE ONLY, NEVER RESUBMIT" is narrower than actual recovery effects: recover can restore subscriptions and repair missing protection. Entry resubmission is explicitly avoided; repair may legitimately create/modify protection. Audit must not invoke actual recovery against live broker. Startup RESERVED cleanup can race another worker's claim; transition re-reads and validates current state, so SUBMITTING cannot legally transition directly to CANCELLED in that path. Possible recovery exception/availability impact, not demonstrated unsafe cancellation. Require actual isolated process concurrency tests.

## 2. CV-23 — malformed reduction quantity evidence (P0; reproduced isolated verifier)

Executed local `python /tmp/arc-audit-reduction/probes.py` with exact copied verify_broker_reduction fragment from execution_service.py blob 98a6390dc17a0240e05c850c78333b4acd6e55f6, length 3376, FNV-1a 3f76150a matched before execution. Fake client returns deterministic in-memory net rows, broker_product stub accepts NRML/MIS, no real broker, no full repository imports. **11 probes: 7 pass, 4 fail**. No time measurement.

| Fixture | Expected | Observed | Result |
|---|---|---|---|
| Long net 100, SELL 100 | Allow | Allow | PASS |
| Long net 100, SELL 101 | Refuse | Refuse | PASS |
| Long net 100, BUY 50 | Refuse | Refuse | PASS |
| Short net -100, BUY 100 | Allow | Allow | PASS |
| Different product MIS vs NRML | Refuse | Refuse | PASS |
| Unknown broker mode | Refuse | Refuse | PASS |
| Quantity "bad" | Refuse | Refuse | PASS |
| Explicit quantity 0, conflicting net_quantity 100, SELL 50 | Refuse inconsistent evidence | Allow | FAIL |
| Boolean quantity True, SELL 1 | Refuse invalid evidence | Allow | FAIL |
| Fractional numeric 100.5, SELL 100 | Refuse invalid evidence | Allow | FAIL |
| Valid matching row plus non-dict row | Reject incomplete net-book under proposed strict contract | Allow | FAIL |

Root cause: `int(row.get("quantity") or row.get("net_quantity") or 0)` conflates a real zero with absent data and accepts Python coercions; non-dict rows skipped. Fourth failure is proposed whole-book strictness (unrelated malformed row might be safely scoped by validated schema). Broker adapter may normalize input and canonical entry/exit authority may add checks; actual reachability and resulting live exposure unverified. Require explicit field presence, exact whole signed quantities, agreement when both aliases supplied, fail-safe malformed matching/ambiguous evidence, bound account/product and final fresh inventory/revision. Preserve lawful reduction availability; no bypass or blind resend. Parent ARC-RCA-012/002/041 and CV-20.

## 3. CV-24 — recovery CLEAN evidence contract (P0 source review)

startup_recovery calls recover only when broker_client supplied; final CLEAN decision uses unresolved journal/projection/inventory/protection checks and CAS, with no explicit condition requiring current broker observation. A clean local account with absent client may receive CLEAN and last_reconciled_ms, even though no external order book was read by this function. Some callers (e.g. simulated/no-client lifecycle) may intentionally use local-only recovery, and independent SafetySupervisor/broker binding/reconciliation may still prohibit live entries. No executed reproduction or actual live authorization claim. Require distinguish LOCAL_CLEAN from BROKER_RECONCILED for real accounts, exact account/session observation, timestamp/freshness, pending unknowns, and independent gating. Review all live_runtime/simulation callers before any repair. Parent ARC-RCA-012/036/041/058.

## 4. CV-25 — generic protection idempotence (P0 source review)

CanonicalExecutionService.place_protection checks OPEN position, exact account, pending flag, then acquires PROTECTION lease and verifies broker inventory and reference price. The inspected method invokes place_gtt even if existing gtt_id is already present; no explicit existing-trigger adoption/modify branch or exit_order_id check inside that method, and acknowledged projection sets gtt_id/stop/product/pending but does not explicitly assign gtt_qty. It accepts supplied stop/target before falling back to persisted values. These are source-level boundary review points, not a confirmed active-path defect: active engines may use dedicated protection APIs, and caller, inventory and lower-level guards may prevent duplicate placement. Search results show generic method also used by tests and archived runners; exact active caller reachability unknown. Require no new GTT if known active trigger already guards same position, preserve exact remaining qty, no loosening without approved policy, known absence vs ambiguous acknowledgement, durable quantity projection, final exit/protection serialization. Parent ARC-RCA-012/041, CV-13/17/18.

## 5. Dependency map and staged investigation

```text
W0 exact evidence + release scope ------------------+
  |                                                 |
  +--> W1 order identity / ledger / protection <--+ |
  |                                               | |
  +--> W2 risk and funding contract --------------+ |
  |                                                 |
  +--> W3 authentic data and causal replay <---------+
             |        |
             +------> W4 configuration / UX / diagnostics
                          |
             W1 + W2 + W3 + W4 -> W5 independent economic evidence
                                      |
                                  G0–G9 release review
```

W1 and W2 are coupled specifications, not a circular execution dependency: freeze evidence and risk semantics first, then test integration. W3 may investigate data concurrently; no parity/economic conclusion until execution and risk contracts are settled. W4 can discover issues concurrently but must not invent backend semantics. W5 requires predeclared evaluation; no parameter tuning during audit. Priority is canonical financial severity, not certainty, and workstream ordering is a proposed investigation dependency, not authorization to implement.

### W0 — evidence and release boundaries (4 records)

Dependencies: None; parallel read-only work allowed.

Acceptance evidence: Exact candidate SHA, CI failure logs, effective authorization, release scope and mode inventory; no promotion.

| Canonical ID | Priority | Existing status | Finding | Existing acceptance requirement |
|---|---|---|---|---|
| ARC-RCA-005 | P0 | CONFIRMED | API test contract | Offline/wrong symbol negative tests; no fabricated result. |
| ARC-RCA-058 | P0 | CONFIRMED policy distinction | Promotion governance | Owner waiver documented; current Snapback AUTO has promotion gate unless sim/waiver flag. Read actual flags. |
| ARC-RCA-010 | P1 | CONFIRMED / historical UI | Scope and eligibility | Match current release policy to UI; verify simulated and advisory restrictions. |
| ARC-RCA-059 | P1 | CONFIRMED inventory gap | Mode coverage | Registry declares five horizons each for Snapback and SuperTrend; map every mode independently. |

### W1 — execution, identity, reconciliation and protection (8 records)

Dependencies: W0 for exact evidence; W2 for risk contract.

Acceptance evidence: Durable order, fill and position evidence; account-qualified broker identity; zero unknown-to-clean transitions; no duplicate or oversize protection; restart/partial/timeout/final-send fault injection.

| Canonical ID | Priority | Existing status | Finding | Existing acceptance requirement |
|---|---|---|---|---|
| ARC-RCA-012 | P0 | REPORTED | Execution and user losses | Join signal, refusal, intent, fill, stop, exit, costs and broker ledger; unknown cause. |
| ARC-RCA-049 | P0 | HISTORICAL; current arm scope inspected | Gamma admission | Verify full downstream holiday, bid/ask spread, quote age and session gates. |
| ARC-RCA-050 | P0 | CONFIRMED fixed lots; downstream unknown | Gamma risk sizing | Actual stop × quantity risk and costs within allocation. |
| ARC-RCA-030 | P1 | SOURCE CORRECTION; unverified | SuperTrend calibration close | Journal close invokes record_calibration; prove crash-safe exactly-once and partial-fill reconciliation. |
| ARC-RCA-038 | P1 | CONFIRMED interface; store impact unverified | Calibration isolation | Test tenant and simulation/live segregation. |
| ARC-RCA-060 | P1 | REPRODUCED extracted function behavior | Inferred calibration fill | Missing stop fill uses stop level; 4 isolated price tests pass intended mechanism; do not count inferred fill as authoritative. |
| ARC-RCA-043 | P2 | HISTORICAL | Risk attestation | Independent constraints vs self-issued approval. |
| ARC-RCA-041 | P3 | HISTORICAL | Precheck identity | Trace uid/account through all authorization checks. |

### W2 — capital, risk and funding (10 records)

Dependencies: W0; W1 evidence contract.

Acceptance evidence: Explicit risk units and precedence; authoritative capital, margin, fees, daily limits and cross-day rules; cash+MTM and per-lane caps; no exposure increase under unknown evidence.

| Canonical ID | Priority | Existing status | Finding | Existing acceptance requirement |
|---|---|---|---|---|
| ARC-RCA-028 | P0 | SOURCE CORRECTION; extracted tests FAIL | Snapback day controls | New dispatcher calls scalp_day_blockers; seven same-day/boundary tests pass; two cross-day tests fail. Trace all downstream controls and recovery. |
| ARC-RCA-029 | P0 | SOURCE CORRECTION; unverified | Snapback risk cap | Shared MAX_RISK_PCT now used in backend; verify UI, effective capital and admission. |
| ARC-RCA-031 | P0 | HISTORICAL | Simulation equity | Multi-day loss carry, equity and breaker tests. |
| ARC-RCA-033 | P0 | CONFIRMED mechanism; exposure unverified | Fill-envelope risk | Effective allocated risk and INR cap at actual fill limit. |
| ARC-RCA-034 | P0 | CONFIRMED mechanism; exposure unverified | Manual daily loss | Open MTM threshold with separate account guard verification. |
| ARC-RCA-037 | P0 | HISTORICAL | Simulation risk parity | Same effective risk, unknown equity fail-safe and zero real egress. |
| ARC-RCA-056 | P0 | CONFIRMED | Unified capital and margin | Entry lot quantity lacks funding/margin reservation at inspected entry path. Test insufficient capital and gaps. |
| ARC-RCA-061 | P0 | REPRODUCED extracted function | Cross-day loss and cooldown | Prior-day opened, today closed non-swing position omitted by opening-date filter; 2 failed acceptance tests. Separate open-date trade count from close-date realized P&L/cooldown; trace wider account controls. |
| ARC-RCA-032 | P2 | HISTORICAL | Risk UI cap | Current frontend bounds vs backend; honest normalization. |
| ARC-RCA-053 | P2 | HISTORICAL | EMA risk units | Percent/fraction round trip and boundaries. |

### W3 — historical data and causal execution (19 records)

Dependencies: W0; W1/W2 semantics before claiming production parity.

Acceptance evidence: Authentic data provenance; closed bars; deterministic prefix tests; causal entry/exit; lot and fill fees; mark vs realized; portfolio and time statistics.

| Canonical ID | Priority | Existing status | Finding | Existing acceptance requirement |
|---|---|---|---|---|
| ARC-RCA-001 | P0 | CONFIRMED | Data provenance / shared loader | Reject missing provider history without generating real-market P&L. |
| ARC-RCA-002 | P0 | CONFIRMED | Instrument identity | Exact instrument token or typed failure; SBIN must never replay NIFTY. |
| ARC-RCA-003 | P0 | CONFIRMED | Portfolio semantics | Per-instrument ledger and aggregate exposure; otherwise unsupported. |
| ARC-RCA-004 | P0 | CONFIRMED | Provenance display | No REAL DATA claim before provider verification. |
| ARC-RCA-015 | P0 | CONFIRMED | Same-bar ordering | Adverse-first or uncertainty/tick evidence; test both trajectories. |
| ARC-RCA-016 | P0 | CONFIRMED | Trailing chronology | Next eligible bar or ordered tick application. |
| ARC-RCA-017 | P0 | CONFIRMED | Tranche accounting | Independent quantities, fees, realized cash and MTM. |
| ARC-RCA-018 | P0 | CONFIRMED | Equity and terminal exposure | Full MTM, starting equity and explicit open position at test end. |
| ARC-RCA-019 | P0 | CONFIRMED | Fabricated volume | No volume-dependent signals without authentic volume. |
| ARC-RCA-020 | P0 | CONFIRMED | Inferred timestamps | Exact timezone, exchange sessions and chronology. |
| ARC-RCA-007 | P1 | CONFIRMED | Signal definitions and parity | Versioned math, golden vectors and explicit surrogate models; separately test indicator averaging. |
| ARC-RCA-008 | P1 | CONFIRMED | Determinism | Stable local seed, synthetic demo segregation. |
| ARC-RCA-009 | P1 | CONFIRMED | Provider diagnostics | Typed, redacted provider errors; no silent fallback. |
| ARC-RCA-013 | P1 | CONFIRMED / design limitation | Modelled options | Separate theoretical premium results; exact contract/bid-ask/fees for authoritative fills. |
| ARC-RCA-021 | P1 | CONFIRMED | CAGR | True elapsed calendar dates, no out-of-scope df. |
| ARC-RCA-022 | P1 | CONFIRMED | Risk statistics | Correct sample frequency; undefined ratios not sentinels. |
| ARC-RCA-023 | P1 | CONFIRMED | MAE/MFE | Excursions limited to actual exposure. |
| ARC-RCA-024 | P1 | CONFIRMED | Unequal comparison costs | Equal V1/V2 friction or separately justified measured fill improvement. |
| ARC-RCA-057 | P1 | REPRODUCED extracted function | Monte Carlo drawdown and dependence | Five -10 losses on 100: reported 44.44% vs 50%. Include opening equity; block/cluster resampling or qualify IID. |

### W4 — configuration and operator diagnostics (16 records)

Dependencies: W0; authoritative W1–W3 contracts.

Acceptance evidence: Role/owner/revision tests, persistence, capability-aware controls, explicit refusal and UI/backend agreement. Preserve valid exits and review contracts.

| Canonical ID | Priority | Existing status | Finding | Existing acceptance requirement |
|---|---|---|---|---|
| ARC-RCA-006 | P1 | CONFIRMED | Research catalog | Truthful mode-specific capabilities and unsupported reasons. |
| ARC-RCA-011 | P1 | REPORTED | Authoring | Reproduce create/edit/save/activate; owner, revision, CAS and readback. |
| ARC-RCA-036 | P1 | CONFIRMED flag check; runtime unknown | Entry refusals | Read flags and account state; do not bypass intended protections. |
| ARC-RCA-040 | P1 | HISTORICAL | Preset overwrite | Preview complete diff and CAS rollback. |
| ARC-RCA-044 | P1 | HISTORICAL | Unbound scalp knobs | Flip PCR/OI/VWAP switches in causal fixtures. |
| ARC-RCA-045 | P1 | HISTORICAL | ADX configuration | Boundary 24/25/40 under both toggle states. |
| ARC-RCA-046 | P1 | HISTORICAL | Unsupported live settings | Explicit capability rejection before activation. |
| ARC-RCA-055 | P1 | CONFIRMED capability boundary | Price Rules edit | Router has create, command, exit; no edit route. Verify immutable-plan versus versioned edit contract. |
| ARC-RCA-014 | P2 | CONFIRMED | Duplicate run UI | One obvious action and in-flight dedup. |
| ARC-RCA-039 | P2 | HISTORICAL | Simulation alerts | Rerun historical tests with isolated fixture DB. |
| ARC-RCA-042 | P2 | HISTORICAL | Heuristic score | Do not imply calibrated probability without evidence. |
| ARC-RCA-047 | P2 | HISTORICAL | Mode default/documentation | Separate expiry, timeframe and settings by lane. |
| ARC-RCA-051 | P2 | HISTORICAL | Gamma diagnostics | Consistent arm/board refusal reason. |
| ARC-RCA-035 | P3 | HISTORICAL | Documentation drift | Reconcile current sweep and sim kill-switch semantics. |
| ARC-RCA-048 | P3 | HISTORICAL | Gamma settings labels | Trader-readable labels. |
| ARC-RCA-054 | P3 | HISTORICAL | Snapback backup test | Rerun fixture failure; retain fail-closed behavior. |

### W5 — independent economic evidence (4 records)

Dependencies: W0–W4 accepted for relevant engine/mode.

Acceptance evidence: Frozen genuine data and costs; out-of-sample/forward tests, uncertainty and tail robustness; no tuning to held-out data. Archived/simulation records retained as inventory, not prioritized active repairs.

| Canonical ID | Priority | Existing status | Finding | Existing acceptance requirement |
|---|---|---|---|---|
| ARC-RCA-025 | P1 | HISTORICAL | SuperTrend economic evidence | Revalidate tested wrapper on genuine historical premiums and frozen holdout. |
| ARC-RCA-026 | P1 | HISTORICAL | Adaptive Edge economic evidence | F102 zero directional calls; preserve gate, test authentic labels/features. |
| ARC-RCA-027 | P1 | HISTORICAL | Snapback swing economic evidence | 198 modelled trades/13.05% DD insufficient for policy; separate lanes. |
| ARC-RCA-052 | P1 | HISTORICAL | EMA economic disclosure | Measured negative/insufficient sample; current exact modes unknown. |

## 6. Backlog integrity and blockers

Exactly 61 unique canonical IDs assigned once to six workstreams: W0 4, W1 8, W2 10, W3 19, W4 16, W5 4. Canonical priorities unchanged: P0 23, P1 26, P2 8, P3 4. Supplemental CV-01–25 are evidence subcases and related families, not 25 independent extra defects or closed items. CV-23 reproduced, CV-24/25 source review only. Prior 72 reported probes (39 pass,33 fail/mismatch) not rerun; 11 new probes (7 pass,4 fail) -> 83 reported targeted comparisons (46 pass,37 fail/mismatch). These are not full regression or independent bug counts. No G0–G9 gate fully passed.

Exact integrated regression, authenticated runtime and broker evidence, full repository-wide call graph and discoverable archive/research inventory, corrected historical replay, independent review, Arc To-do persistent read-back still pending. Active-mode A–Q report fields populated, not verified. Preserve historical evidence and archived strategy scope. No change to actual policy, executable code, broker state, merge or deploy. To-do reconciliation: existing two pending source records refer to same audit; find existing live task first, update once and verify persistent ID only when authenticated runtime available. No fabricated To-do ID or claim of synchronization.
