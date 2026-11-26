# Arc — active execution authority call graph and shared-risk crosswalk

25 November 2026. Reopened uploaded sterlingaudit.docx; paragraphs 44/56/58/541 prohibit implementation and deployment, allow investigation and documentation. Pinned #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #830 5ffff987fc56800630b7bdcfaf061f6c912d8709; all drafts, unmerged. Source graph covers inspected active entry paths and selected exit/protection/recovery boundaries, not exhaustive static analysis of every endpoint or dynamic dispatch. No actual orders, production state reads or settings changes.

## 1. Entry call graph (source evidence)

```text
SuperTrend service (manual/auto) ---- canonical_strategy_entry.submit_entry
Gamma arm ------------------------- canonical_strategy_entry.submit_entry
Snapback live executor ------------ _submit -> execution_service.submit_order
Price Rules submit ---------------- ExecutionRequest + RiskApproval -> submit_order
                                         |
                         CanonicalExecutionService.submit_order
                         account_lock(uid), loop-local
                                         |
                         _submit_order: validate request / exposure effect
                         feature + release scope + bound RiskApproval
                         fee refresh + live/family gates + SafetySupervisor
                         release authority + server identity/config scope
                         Price Rules owned plan check (real transport)
                         capital evidence + shared_risk.entry_refusal
                         day-one live_minimum_gate.evaluate_entry (real)
                                         |
                         durable reserve / existing-intent return
                         reduction proof when applicable
                         claim_submission / authenticated account check
                                         |
                         canonical capability + before_send callback
                         feature / scope / plan / release / shared risk
                         approval age / account generation / safety
                                         |
                         KiteClient._place -> capability/reduction bound
                         limiter -> recheck_before_send_async -> HTTP post
                         eligible explicit AMO or 429 retry rechecks
                                         |
                         ACK / unknown send / reject -> journal and recovery
                         strategy-specific fill, position, stop projection
```

Source anchors: [backend/app/services/kite_engine/service.py 280](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/service.py#L280), [backend/app/services/kite_engine/service.py 445](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/service.py#L445), [backend/app/services/kite_engine/service.py 1573](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/service.py#L1573); [backend/app/services/gamma_move_runner.py 776](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py#L776); [backend/app/services/snapback_live_executor.py 1326](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/snapback_live_executor.py#L1326); [backend/app/services/price_rules.py 330-L340](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/price_rules.py#L330-L340); [backend/app/services/canonical_strategy_entry.py 54-L145](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/canonical_strategy_entry.py#L54-L145); [backend/app/services/execution_service.py 426-L575](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L426-L575), [backend/app/services/execution_service.py 685-L850](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L685-L850), [backend/app/services/execution_service.py 977-L1048](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L977-L1048); [backend/app/services/exchanges/kite/client.py 610-L689](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/exchanges/kite/client.py#L610-L689); [backend/app/services/execution_identity_lock.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_identity_lock.py).

This is evidence of convergence for the inspected paths, not proof no legacy or direct transport bypass exists. Release permission source independently requires current clean source and CI certification on real-money entries; protected Snapback continuation has special scope. Actual release authority state, deployed SHA, master switches and actual user/account eligibility remain UNKNOWN.

## 2. Reduction/protection/recovery boundary

| Path | Verified source mechanism | Outstanding proof |
|---|---|---|
| Canonical reduce/close | verify_exposure_effect uses durable account/user/symbol inventory; zero/wrong side/overshoot/read error reclassifies as increase. verify_broker_reduction reads exact exchange/product/symbol live inventory before claim; ReduceBound holds transport contract, closing side and quantity. | External change during rate limiting, account generation change, ledger provenance across strategies, exact reduction proof before actual write. |
| SuperTrend | execution_lifecycle consumes journal events, protects and recovers pending triggers; monitor has EXIT lease. | CV-09/10/12/13: cumulative residual, calibration, account collision, lease ownership. |
| Snapback | executor hedges confirmed option fill, protection before hedge, exact hedge mismatch handling. | CV-18/19/20: shared reconciliation and incomplete hedge gate; integrated recovery. |
| Gamma | resolve known entry, ensure protection, settle known exit, partial remainder re-protection. | CV-04/17: freshness at actual send and exact protective quantity. |
| Price Rules | exit_owned uses durable preparation/exit claim, verifies/cancels owned stop, canonical REDUCE; observe projects fills and triggered children. | CV-14/15/16: stale price/status, ignored quarantine, revision semantics. |
| Shared protection admission | protection_health.position_fault blocks pending states and checks broker stop quantity for supported positions; Snapback ENTERING/EXITING/RECONCILING blocks new exposure except tightly proved hedge continuation. | Confirm every caller and final-send behavior; local helper failures do NOT prove global bypass. |

Source anchors: [backend/app/services/protection_health.py 12-L154](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/protection_health.py#L12-L154); [backend/app/services/kite_engine/execution_lifecycle.py 765-L843](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/execution_lifecycle.py#L765-L843); [backend/app/services/gamma_move_runner.py 929-L1020](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py#L929-L1020); [backend/app/services/price_rules.py 556-L618](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/price_rules.py#L556-L618); [backend/app/services/snapback_live_executor.py 855-L942](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/snapback_live_executor.py#L855-L942). Cross-process account_lock is not a database mutex; durable journal claims/fences are separate. Actual multi-worker testing remains required.

## 3. Risk policy dimensions (do not collapse unlike quantities)

| Dimension | SuperTrend | Snapback | Gamma | Price Rules |
|---|---|---|---|---|
| Strategy-local risk | percent stop-distance sizing, candidate fill envelope, manual daily loss | option budget, day controls, actual hedge/margin, declared 2% cap | fixed lots plus candidate book and stop-risk checks | plan lots, stop points, quote/depth and funded entry |
| Optional shared selected allocation / per-trade cap / loss | selected alias supertrend | selected snapback | selected alias gamma_unwind | not selectable in SharedRiskConfig.Strategy |
| Shared entry commitment basis | max(approved capital, priced notional) when selected | same except proven protected hedge | same when selected | no optional selection; common mandatory gates still apply |
| Common canonical entry | feature, release scope, bound approval, safety supervisor, identity, journal | same | same | same + owned plan check |
| Day-one live envelope | approved positive capital else priced notional | same | same | same |
| Final send | repeated release / optional shared-risk / safety / age / identity checks | same with exact hedge evidence where applicable | same | same + plan check |

Source: [backend/app/services/shared_risk.py 10-L60](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py#L10-L60), [backend/app/services/shared_risk.py 107-L169](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py#L107-L169), [backend/app/services/shared_risk.py 181-L280](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py#L181-L280); [backend/app/services/live_minimum_gate.py 89-L180](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/live_minimum_gate.py#L89-L180), [backend/app/services/live_minimum_gate.py 266-L317](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/live_minimum_gate.py#L266-L317).

Key distinctions:
- Stop-risk budget = planned adverse distance times quantity, not a guaranteed maximum realized loss.
- Committed premium/notional = order exposure ceiling; futures initial margin is different from notional. Optional shared per_trade_risk_inr is conservatively used as committed value cap in entry_refusal, while SuperTrend sizing derives a percentage from it. A single label can therefore have two meanings. CV-05 requires approved precedence and UI semantics; do not alter policy.
- Shared config keyed by uid, allocation is evaluated against requesting account inventory/reservations, loss uses uid-level daily loss. Confirm intended user vs account aggregation. Do not assume pooled cross-account capital or isolated P&L.
- Price Rules absent from selectable strategies is confirmed source scope, not a proven bug. Its release scope hash still incorporates shared config. Verify operator expectations and UI before any expansion.
- Proven Snapback hedge exception bypasses selected shared caps and release refusal only for exact durable protected hedge, including scaled quantity, plan identity and prior zero-fill retry proof. Other mandatory checks remain. Test both valid continuation and invalid partial/conflicting evidence. Do not block legitimate risk-reducing hedge repair or relax origination checks.

## 4. CV-21: capital measurement discrepancy (P0 policy/acceptance review)

Executed 8 controlled Python comparisons in local isolated interpreter against two fingerprint-matched source fragments: **6 passed, 2 failed proposed full-notional invariants**. _order_value 701 chars/FNV-1a d8a568f4 from live_minimum_gate.py; committed_value 503/5c0288a8 from shared_risk.py blob 458f774d730bf7eb50ba23ab0d8c452e341cb643. SimpleNamespace request fixtures; no actual order, data replay, full module imports or financial advice. No test elapsed time measured.

| Case | Observed | Proposed acceptance | Result |
|---|---:|---:|---|
| Limit 120 x100, approval 10000 | 10000 | 12000 executable ceiling | FAIL |
| Futures 24000 x50, margin approval 150000 | 150000 | 1200000 if full-notional policy | FAIL |
| Matching limit approval 12000 | 12000 | 12000 | PASS |
| Missing approval, priced limit | 12000 | 12000 | PASS |
| Unpriced market, missing approval | None | None | PASS |
| Shared commitment limit | 12000 | 12000 | PASS |
| Shared commitment futures | 1200000 | 1200000 | PASS |
| Shared commitment missing futures price | NaN | unknown | PASS |

The day-one _order_value trusts positive approved capital instead of taking max with priced ceiling; shared committed_value does take max. Price Rules request uses book.ask * qty as approved capital while rounded-up LIMIT can be above ask (source [backend/app/services/price_rules.py 308-L340](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/price_rules.py#L308-L340)). No evidence actual broker book violates tick alignment. This may be intentional distinction between margin/premium and gross notional in different policies; not two proven runtime bugs. Require explicit owner-approved definitions and tests with rounded price, futures margin, fees, stale/absent evidence, exact cap boundaries and selected/unselected strategies. Parent ARC-RCA-033/050/056/012, related CV-05.

## 5. CV-22: risk approval binding and final freshness (source review, P0)

RiskApproval and valid_approval bind uid/account/symbol/side/qty/generation/strategy/signal and <=60s timestamp. They do not explicitly carry exchange, product, executable limit/trigger price, quote source/time or full request digest. canonical_strategy_entry creates approval after fetching capital, not at original quote observation. These are not by themselves proof of forged approval or externally callable injection: strategy-specific server plan/release identity, bound broker transport and canonical risk checks also exist. The final callback rechecks shared risk and SafetySupervisor, but does not explicitly call the async live_minimum_gate.evaluate_entry again. Need trace equivalent lower-level safety constraints, test quote/price/contract mutation and cap changes through rate limiter/retries and fail closed for unsupported evidence. Preserve current capability model, legitimate reductions and protected hedge continuation. Parent ARC-RCA-043/041/033/049/012; related CV-04. Source [backend/app/services/execution_service.py 79-L119](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L79-L119), [backend/app/services/execution_service.py 536-L565](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L536-L565), [backend/app/services/execution_service.py 986-L1048](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L986-L1048), [backend/app/services/release_entry_authority.py 23-L66](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/release_entry_authority.py#L23-L66).

## 6. Required cross-engine verification matrix

| Test | Expected acceptance | Applicable |
|---|---|---|
| Exact request mutation after approval | Reject conflicting identity/price/qty, no new exposure | All |
| Capital margin vs priced ceiling | Correct declared measure for each independently named cap | All, especially futures hedges |
| Shared cap disabled/selected | Mandatory protections always remain; selected caps apply precisely | All |
| Day-one cap changes during queue/retry | Re-evaluate required constraints before send | All |
| Unknown broker inventory/partial fill | Preserve pending/quarantine, no invented flat state | All |
| Same uid/account different worker, distinct intent | No duplicate/overshoot or stale protective change | All |
| Snapback exact protective hedge continuation | Allow only proven durable matching continuation; reject wrong size, identity or uncertainty | Snapback |
| Actual broker stop covers residual | Reconcile exact identity/quantity before reporting protected | All |
| SAFE_MODE/halt engages before send | No increase, existing lawful exit path retained | All |
| Exact deployed release and CI evidence missing | Typed refusal on real originator; no fabricated approval | All |

## 7. Current completion boundary

Previous reported targeted 64 checks (33 pass, 31 fail) not rerun. Current 8 isolated policy comparisons (6 pass, 2 mismatches): cumulative reported 72 (39 pass, 33 fail), not full regression and not all failures confirmed defects. CV-21/22 supplement earlier 20 and are mapped to existing 61 canonical investigation families; formal dedup/closure pending. A–Q reports populated; active entry call graph and risk crosswalk now documented; complete repository-wide execution/transport/cancellation/recovery call graph remains outstanding. Authenticated runtime, actual To-do synchronization, corrected historical replay, full regression and independent release approval unverified. No G0–G9 gate fully passed. No executable changes, merge, deploy, broker or configuration mutations.