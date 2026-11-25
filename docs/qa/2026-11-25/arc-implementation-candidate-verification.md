# Arc implementation candidate verification — 25 November 2026

Scope: read-only candidate review, isolated function checks and documentation. The reattached master audit prohibits declaring source patches verified without execution. No executable changes or broker writes in this batch.

## Exact identities and CI

Main readback: `b535eca9bbcfc840f6f421404b0b447d9b925552`.

| PR | Candidate head | Commits ahead | Changed files | Latest workflow results |
|---|---|---:|---:|---|
| #830 | 5ffff987fc56800630b7bdcfaf061f6c912d8709 | 7 | 3 | 6 failed |
| #831 | f8ef31de48c10d2f143691eeb96d9bb4c672e219 | 21 | 11 | 7 failed |
| #833 | 861c05c1fcdf63112bfc9facca635c5bb11a5e6e | 29 | 16 | 7 failed |

All draft and unmerged; all 0 commits behind the same main. The 30 changed paths are disjoint across the three implementation PRs; this does not establish semantic integration compatibility. CI runs: [#830](https://github.com/nageshmadaram/sterling/actions/runs/45584238660), [#831](https://github.com/nageshmadaram/sterling/actions/runs/45593534443), [#833](https://github.com/nageshmadaram/sterling/actions/runs/45594585758). Latest #833 backend Python 3.13 job 139137214589 and frontend type-check job 139137214392 logs both return 404 BlobNotFound. Python 3.12 cancelled; E2E and parity matrix skipped. Root cause unknown, not a billing diagnosis. Local git ls-remote reproduced DNS failure.

## Executed evidence

Pinned #833 helper sources copied into local test harness with length and FNV-1a equality checks: sizing.fill_envelope_refusal 853 chars / e35b97a, gamma_move_runner.gamma_entry_book_refusal 1149 chars / bddd15c7. Import seam stubbed only to bind the actual extracted sizing helper. Command: python -m pytest -q /mnt/data/arc-audit/test_admission_pinned.py --tb=short. Result: 20 passed in 0.05s (11 sizing, 9 Gamma). Boundary cases: both directions, exact risk budget, exceeded budget, wrong stop, NaN, infinite risk, zero capital, fractional quantity, invalid direction; Gamma valid book, depth, crossed book, spread, ask above limit, funding, risk, ask at/below stop and NaN. This is isolated function evidence, not repo-imported or runtime integration. Prior 34 isolated checks occurred at earlier heads and were not rerun here.

## Additional candidate findings / acceptance checks

| ID (candidate finding; not a new canonical master count) | Priority | Evidence | Required acceptance |
|---|---|---|---|
| CV-01 | P0 | #833 backtest.py 530–575: model expiry cap searches candle OPEN timestamps, then may use full candle CLOSE and label it with opening time. A candle starting exactly at expiry can use prices after expiry. | Explicit event timestamps; no close after expiry; use last eligible observed price or unresolved mark. Prefix invariance tests for expiry inside a candle and exactly at open/close. |
| CV-02 | P1 | #833 backtest.py 510–514 uses shorts[i] unconditionally, while scanner.py 291 masks entry shorts if cfg.allow_short false. Default config false. | Explicit research override vs production policy, preserve counter-signal exit mask; no unauthorized bear-entry results in parity mode. |
| CV-03 | P0 review | #833 backtest.py 247 calls freeze_policy with sterling-kite; live service.py 366 and 1548 use supertrend. | Same canonical identity for live-policy evidence; prove plan identity and relevant version/hash match. |
| CV-04 | P0 review | #833 gamma_move_runner.py arm: separately timestamped book and entry_evidence; capital/shared risk reads occur after quote-age check. Only signal/session refreshed before submit. | At final admission validate coherent quote/contract/size evidence with bounded age; no writes on stale quote or account drift; test delayed capital read, mismatching book metadata and account swap. |
| CV-05 | P0 policy review | shared_risk.sizing_inputs replaces configured risk_pct with INR cap-derived pct, then caps at MAX_RISK_PCT. E.g. 0.5% configured and INR cap equivalent to 2% becomes 2%. | Establish authoritative precedence; if both are limits use stricter cap. Test simultaneous percentage, allocation and INR cap. Do not change policy absent explicit decision. |
| CV-06 | P0 | All latest candidate workflows failed; full regression, authentic replay, runtime order lifecycle unavailable. | Exact-head backend/frontend, typecheck, E2E, fault injection, merged-candidate regression and independent approval. |
| CV-07 | P1 | #833 policy helper may fail on missing scheduled future candle even if earlier stop would close trade; already disclosed. | Evaluate missing scheduled observation only if position survives to deadline, distinguish missing data vs real forced exit. |
| CV-08 | P0 | #833 replay still uses modeled terminal marks in closed-trade aggregates; marks are not authoritative fills. | Separate unresolved exposure, marked P&L and realized fills; prevent promotion from modeled liquidation. |

Source anchors: [dedicated replay](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/backtest.py#L510-L585), [scanner](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/scanner.py#L282-L299), [live service](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/service.py), [Gamma](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py), [shared risk](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py). CV-01/02/07/08 source-level findings; CV-03/04/05 integration or policy review, not confirmed live failure. No claims of economic uplift.

## Gate status

G0 provenance: partial candidates, not verified. G1 versioned config: partial candidates, not verified. G2 causal signals: open CV-01/02. G3 eligibility: isolated checks pass, integration open. G4 execution lifecycle: unverified. G5 protective exits: partial, unresolved timing and marks. G6 risk/margin: isolated checks pass, actual historical margin and shared-policy precedence open. G7 P&L: partial, marked-vs-realized separation open. G8 economic evidence: no corrected real-data replay. G9 release: blocked. No G0–G9 gate considered passed.

Arc To-do live synchronization not verified; no fabricated ID. Preserve the master register's 61 canonical investigation records until reconciliation; candidate findings are a supplement, not a blindly incremented total. No merge, deployment or safety flag changes.


## Continuation: executed CV-01 / CV-02 acceptance probes

Reattached master specification was read from the actual DOCX; section 3 (audit/discovery/documentation only) prohibits executable fixes, production changes and deployment. PR heads #830, #831, #833 unchanged. Local git remote again fails DNS. No new full regression result.

Pinned candidate #833 `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`, backtest.py blob `f7d4c04460ae99f63cdba51ee445871b52021fa6`. Four source fragments copied and matched to remote FNV-1a (character count/hash):
- Entry direction branch: 179 / 0bc904fb.
- Modeled expiry calculation: 65 / 333009c6.
- Exit-selection and DTE calculation: 1624 / a6b15d2b.
- BacktestTrade construction: 410 / c4783a1c.

Executed `python -m pytest -q test_expiry_candidate.py --tb=short` in local isolated harness: **5 failed, 1 passed in 0.07s**. Source fragments individually fingerprint-verified; not a repository import. No full-function equivalence claim: full manually copied function did not match the remote fingerprint and was not executed. Exit resolver was stubbed to return series-end (no strategy exit), trade constructor captures fields. No actual BS pricing, broker or market history was used.

| Probe | Expected | Observed | Result |
|---|---|---|---|
| CV-01 expiry exactly at hourly bar open | Post-expiry candle close cannot alter selected exit spot | Changing only post-expiry close 101 -> 200 changed exit spot 101 -> 200 | FAIL |
| CV-01 expiry 30 min into bar | Same prefix invariance | 101 -> 200 | FAIL |
| CV-01 expiry 59 min into bar | Same prefix invariance | 101 -> 200 | FAIL |
| CV-01 mark time | Trade exit timestamp cannot precede the availability of the selected close | exit_ms 7200000 vs available 10800000 (relative fixture timestamps) | FAIL |
| CV-02 long-only configuration | Bear transition cannot open PE when allow_short=False in parity context | Entry fragment selects PE | FAIL |
| Positive control | Bull transition selects CE | CE | PASS |

CV-01 now **REPRODUCED (isolated fragments, controlled OHLC)**. Root cause: cutoff searches bar OPEN timestamps with right-inclusive search; fallback uses close of that bar, then trade record uses open timestamp. This allows future information and misdated theta/cost estimates. Do not infer magnitude of aggregate financial effect.

CV-02 now **REPRODUCED (isolated direction branch)** for parity acceptance; scanner masks short entries when allow_short=False. The research runner may legitimately support a separate two-sided hypothesis; it must be explicitly identified and not presented as production parity. Directional exit masks must remain intact.

No new canonical IDs or revised 61-record count. CV-03–08 remain as previously documented, full application tests and authentic market data unavailable. G2 causal signals remains open; G5/G7 also open for valuation timestamp and terminal mark distinction. No acceptance gate fully verified.

Next: validate exact event-time handling across shared unified and dedicated engines, trace final Gamma quote age/contract/account identity, resolve risk-policy precedence with explicit owner-approved contract, and recover exact-checkout tests. Preserve all draft PRs and do not implement in this audit phase.


## Continuation: executed CV-04 / CV-05 / CV-08 acceptance probes

Reopened attached master DOCX; section 3 expressly prohibits implementation, risk limit changes, merging, and deployment. Pinned #833 head remains 861c05c1fcdf63112bfc9facca635c5bb11a5e6e. Executed local isolated harness `python -m pytest -q /tmp/arc-audit-current/test_candidate.py --tb=short`: **3 failed, 5 passed in 0.08s**. Three copied fragments verified against remote character counts and FNV-1a fingerprints before execution:
- shared_risk.py blob 458f774d730bf7eb50ba23ab0d8c452e341cb643, sizing_inputs: 799 / 2b62c7b5.
- gamma_move_runner.py blob af234674b48be5086593b9e04739296d544743ab, quote-age through evidence exception-handler block: 1869 / 5518a8c7.
- backtest.py blob f7d4c04460ae99f63cdba51ee445871b52021fa6, _stats_from_trades: 1806 / 2723343d.

| Probe | Expected acceptance | Observed | Result |
|---|---|---|---|
| CV-04 initial quote age 59s, funding delay 2s | Refuse stale book at 61s | Local block returns normally (harness ok=True) | FAIL |
| CV-04 initial age 61s | Refuse | Refused | PASS |
| CV-04 initial age 10s, delay 2s | Pass freshness check | Passed | PASS |
| CV-05 configured 0.5%, allocation 50,000, INR cap 1,000 | 0.5% / INR 250 if both are ceilings | 2% / INR 1,000 | FAIL against proposed minimum-of-limits contract |
| CV-05 configured 1.5%, INR cap 500 | 1% | 1% | PASS |
| CV-05 configured 2%, INR cap 1,000 | 2% | 2% | PASS |
| CV-08 completed INR 100 plus terminal mark INR 500 | Completed-only count 1, P&L 100; mark separate | Count 2, P&L 600 | FAIL |
| CV-08 two modeled completed exits | Count 2, P&L 600 | Count 2, P&L 600 | PASS |

CV-04 reproduced **local admission freshness gap only**: funding latency was simulated with an injected clock, unrelated gates stubbed as passing, no actual broker calls. Canonical submit_entry independently fetches capital and constructs new RiskApproval timestamp, then execution_service.py lines 986–1048 rechecks release/shared risk, approval age, account generation and safety before send. The checked final block does not explicitly bind the original Gamma quote timestamp; RiskApproval freshness is not equivalent to quote freshness. Need trace other release/broker checks before claiming end-to-end bypass. Acceptance: immutable contract/book/source timestamp binding, age revalidation at final send, delayed funds/fee reads, stale/missing/changed evidence, zero exposure increase on refusal; preserve downstream safeguards.

CV-05 reproduced **policy behavior, not established bug**: current helper replaces percentage with INR-derived rate and applies 2% global cap; the tested min-of-both contract is an audit hypothesis, not an approved policy. 4x planned stop-risk budget in the fixture, not actual loss. Resolve UI/config precedence with owner, test both overrides and simultaneous caps, reject unknown/nonfinite evidence; do not modify configuration during audit.

CV-08 reproduced **statistical classification gap**: aggregation does not inspect exit_reason, counts terminal marks as wins/losses and includes their modeled P&L in net and expectancy. Marked equity is useful, but separate completed modeled exits, unresolved terminal marks and actual fills; no claim of authoritative realized P&L from any research fill. Stub stats constructor used, arithmetic is pinned source. No market-data or broker runtime proof.

Prior targeted CV-01/02: 5 failed/1 passed. This batch: 3 failed/5 passed. Across these two defect-reproduction batches only: 8 failures/6 passes of 14 tests; not overall application pass rate. No change to 61 canonical records, no new canonical defect count, no G0–G9 gate fully verified. Full exact checkout, CI root cause, historical performance, independent release review and Arc To-do live readback remain unavailable. CV-03/CV-07 still source-level review. No executable source changes.


## Continuation — CV-03, CV-07 and SuperTrend exit projection boundaries

Reopened the actual attached DOCX section 3: audit/discovery/documentation only; no executable changes. Current main readback b535eca9bbcfc840f6f421404b0b447d9b925552; all three implementation candidate heads unchanged. Candidate #833 head 861c05c1fcdf63112bfc9facca635c5bb11a5e6e.

Executed 11 controlled Python assertion comparisons in an isolated harness (not pytest or full repo import): **5 passed, 6 failed**. Copied source matched remote character counts and FNV-1a before execution:
- backtest.py blob f7d4c04460ae99f63cdba51ee445871b52021fa6, _policy_exit_open and _policy_admission: 4389 / 5d3c8f23. Calendar, mode freeze, market-hours and cap dependencies stubbed; fixed 20-minute deadline.
- execution_lifecycle.py blob 44e9fcd79a999d4f7ccd52b1a83c3fdef99fcef2, exit quantity projection through calibration call: 1320 / af28333e. Inventory, journal state, persistence and calibration dependencies stubbed; fragment executed in isolation.

| Probe | Expected | Observed | Result |
|---|---|---|---|
| CV-03 canonical strategy identifier | supertrend | sterling-kite | FAIL |
| Scheduled deadline present | index 21 | index 21 | PASS |
| CV-07 deadline missing with later tape observations | Earlier completed exit can be resolved first | ValueError before exit resolver | FAIL |
| Tape ends before deadline | None, empty refusal | None, empty refusal | PASS |
| Noncontiguous signal/entry | signal_not_contiguous | signal_not_contiguous | PASS |
| Exit projection: no inventory; 100 units, cumulative 40 twice | 60 OPEN, 0 calibration | 20 OPEN, 0 calibration | FAIL |
| Exit projection: no inventory; cumulative 40 then 70 | 30 OPEN, 0 calibration | 0 OPEN, 0 calibration | FAIL |
| Inventory-backed repeat: net 60 | 60 OPEN, 0 calibration | 60 OPEN, 0 calibration | PASS |
| Exit projection: no inventory; terminal cumulative 40 repeated 3 times | 60 OPEN, 0 calibration | 0 CLOSED, 1 calibration | FAIL |
| Crash after durable close before calibration, followed by replay | 0 CLOSED, 1 calibration | 0 CLOSED, 0 calibration | FAIL |
| Normal inventory-backed terminal duplicate | 0 CLOSED, 1 calibration | 0 CLOSED, 1 calibration | PASS |

CV-03: source-level call mismatch reproduced at the replay helper boundary. Live service.py lines 366 and 1548 call freeze_policy("supertrend", ...); candidate replay backtest.py line 247 passes "sterling-kite". trade_horizon.py plan_id hashes strategy_id as well as mode, entry_at, mode/calendar/config versions and exchange. Therefore identity payload differs even when holding deadline agrees. No evidence of different actual deadline for the same parameters. Acceptance: canonical strategy identity and matching frozen plan evidence.

CV-07: missing-scheduled-observation exception reproduced from the helper. Source caller backtest.py 379–398 invokes _policy_admission before _exit_bar; the helper receives no price series, so cannot decide whether earlier exit already eliminated exposure. Earlier-stop scenario is an acceptance hypothesis supported by caller ordering, not a full executed end-to-end replay. Acceptance: process causal exits first, only require deadline observation if exposure survives; missing intervening prices must remain explicit unresolved evidence, not invented fills.

Additional candidate lifecycle findings, map to existing master execution/reconciliation/calibration categories, not new canonical count:
- CV-09 P0 conditional: fallback subtracts the order's cumulative filled quantity from the already-decremented position on each observation when authoritative inventory row is absent. Duplicate and increasing cumulative fills understate residual exposure; repeated terminal partial observations can mark the registry closed and trigger calibration while residual quantity remains. db.get_inventory_strict can return None for absent rows and raises on DB failure. Actual _book_exit success normally supplies ledger inventory; reachability under ledger failure/legacy migration/restart and journal dedup must be tested end-to-end. In the inspected exit path _book_exit return is acted on after local projection; no equivalent of the subsequent non-exit accepted/projection_pending guard is visible before the fallback. Do not claim a live incident. Require authoritative inventory or durable per-order delta, idempotent version tracking, reconciliation state before closure, never clear protection/guard for unresolved residual exposure; test duplicate/out-of-order terminal partials and missing/failed ledger.
- CV-10 P0/P1 conditional: persist CLOSED before calling calibration; failure/crash between steps, then replay sees was_closed=True and skips calibration. Fault injected after persistence and before calibration call; normal duplicate control records once. Need actual process-kill/restart and calibration store dedup verification. Durable idempotent close event/outbox or independently reconciled calibration projection; track actual vs proxy price separately.

Cumulative targeted candidate defect probes across last three batches: 25 comparisons, 11 passes, 14 failures (6/14 before this batch; 5/11 now). Not overall application reliability; prior 20 isolated admission checks and earlier implementation tests are separate. No new exact-checkout test result, authentic data replay or broker-runtime verification. All G0–G9 gates remain unpassed; preserve 61 canonical investigation records until deduplicated reconciliation. Arc To-do live readback unavailable. No executable code changes, deployment or live actions.


## Continuation — calibration durability, account identity and protection reconciliation

Reopened the uploaded master DOCX (section 3 audit-only; sections 9 and 13 execution/reconciliation). No executable source changes. #833 pinned head 861c05c1fcdf63112bfc9facca635c5bb11a5e6e unchanged. Executed `python -m pytest -q -s /tmp/arc-audit-1125/test_lifecycle.py --tb=short`: **3 failed, 3 passed in 0.11s**. Four copied fragments matched remote FNV-1a and length before execution:
- calibration.py blob 8d6c5f3863dab49e133c934b4df6b7b850da4826: record_trade 200/f76c344a, _persist_trade 389/6f40c585, record_position_close 883/8b6c687b.
- positions.py blob 4388e4e12f564cbcfce020b34f535e4fd8fc15cc: register/get 289/ed49266b.
Calibration used real temporary SQLite and a controlled in-memory deque; registry used stubbed load/persist. No production DB, broker, real account or external mutation.

| Probe | Expected | Observed | Outcome |
|---|---|---|---|
| Successful calibration write | one row, True | one row, True | PASS |
| Missing calibration table / write error | no false durable success | True, one volatile memory record; warning logged | FAIL |
| Same logical close submitted twice to calibration boundary | one durable record | two identical rows | FAIL |
| Nonfinite exit price | refuse, no row | refused, no row | PASS |
| Same uid/symbol, distinct account IDs, direct register twice | both identities retained or collision refused | second record replaces first | FAIL |
| Distinct users, same symbol | separate records | separate records | PASS |

CV-10 extension (maps ARC-RCA-030/ST-01): persistence catches and logs SQLite errors without propagating a failure; record_position_close returns True anyway. A restart can lose the memory-only calibration sample. Repeated logical close input has no event key and inserts duplicates; does NOT prove that normal journal delivery calls the function twice. Existing caller's CLOSED transition guard reduces duplicates but has a crash gap already reproduced. Acceptance: explicit durable result, event-key uniqueness, replay idempotence and process restart recovery.

CV-11 (map to ARC-RCA-038/ST-10): calibration service singleton uses one app DB; schema and record API carry pnl_pct/regime but no uid/account/mode or live-vs-simulation identity; source-level pooled sample confirmed, policy/consumer impact unverified. Require explicit approved pooling policy, per-tenant/track provenance, and sizing-consumer verification. Do not claim cross-tenant data exposure.

CV-12 (conditional account-identity boundary): direct register/get key by uid+symbol, not account. Canonical register_pending in execution_lifecycle.py 48–69 explicitly rejects prior OPEN/PENDING account collision; consume_order also checks account/exchange/product and recover filters account. Therefore direct registry overwrite is reproduced, not a demonstrated canonical order bypass. Need trace all register callers, concurrency and account-switching behavior, especially closed/rejected replacement and historical reconciliation. Require account-qualified key or enforced single-owner invariant at storage boundary.

CV-13 (protection recovery source-level review): _protect acquires account/user/symbol PROTECTION lease before _place_protection. _reconcile_pending_protection STOP_ACTIVE path invokes _place_protection directly despite its caller-owns-lease contract; recover calls it for account-owned pending rows. Possible same-trigger concurrent MODIFY with stale quantities or stop values, not confirmed duplicate creation. STOP_ABSENT path clears id/pending and calls lease-protected _protect. Unknown-id path retains uncertainty and requests halt; do not weaken it. Verify actual lower-level serialization, lease ownership, active exit claim, stale snapshot and partial-fill quantity before any repair. No broker fault-injection result yet.

Cumulative targeted defect probes across four audit batches: 31 total, 14 pass, 17 fail. No overall app pass-rate claim, no new independent canonical defect count. Exact checkout/CI root cause, protection race integration, actual account isolation, and economic evidence remain unverified. Preserve all G0–G9 gates as not fully passed and the 61 canonical investigation records pending deduplicated reconciliation.


## Continuation — CV-13 protection serialization and lease behavior

Reopened actual sterlingaudit.docx with python-docx. Section 3 remains audit/discovery/documentation only. Main b535eca9bbcfc840f6f421404b0b447d9b925552 and implementation PR heads #830 5ffff987fc56800630b7bdcfaf061f6c912d8709, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e unchanged.

Executed ten controlled comparisons in Python using an isolated temporary SQLite database and a simulated recovery callback, **8 passed, 2 failed against proposed serialization invariants**. No real broker call, production DB, actual concurrent process test or production state mutation. Three fragments matched exact character counts/FNV-1a:
- execution_lease.py acquire 1610/7e811b7c; release 459/b5e43e79. Local transaction adapter reproduces BEGIN IMMEDIATE, SQLite FULL synchronous, separate connections; clock and owner generator injected.
- execution_lifecycle.py blob 44e9fcd79a999d4f7ccd52b1a83c3fdef99fcef2, STOP_ACTIVE/STOP_ABSENT branch 815/7cc77ef8. Callback stubs record intended route, not actual GTT writes.

| Test | Observed | Outcome |
|---|---|---|
| First protection acquisition | Owner acquired | PASS |
| Second same-scope acquisition before expiry | None | PASS |
| Wrong owner release | False | PASS |
| EXIT acquisition with existing PROTECTION lease, same account/user/symbol | Both leases granted | FAIL against proposed mutual exclusion |
| Expired lease takeover | New owner | PASS |
| Old owner release after takeover | False | PASS |
| STOP_ACTIVE recovery while protection lease held elsewhere (fixture exit claim also present) | Direct modification callback invoked with trigger 17, qty 40 | FAIL against proposed recovery serialization |
| Unknown stop verdict | No write callback | PASS |
| STOP_ABSENT verdict | Clears id, invokes normal protection route | PASS |
| New owner's release | True | PASS |

CV-13 extension: exact scope-key SQL permits EXIT and PROTECTION independently. This may be deliberate architecture with separate durable exit claims; it is not itself a proven defect. Recovery STOP_ACTIVE path skips the normal _protect lease and exit-claim checks before _place_protection, whose contract requires ownership. protective_stop.move_stop independently verifies broker inventory and fresh reference price, then calls modify_gtt; inspected Kite transport and capability guard validate operation authority, not this lease. These controls reduce risk but do not by themselves establish serialization of recovery vs concurrent exit or stale snapshot updates. No claim of actual concurrent broker mutation. Lease expiry takeover works as designed; if old holder continues after TTL, stale-owner release prevention alone is not fencing of subsequent sends. Require actual concurrent workers, durable revision/fence, final ownership and residual-quantity checks, lost acknowledgement and active-exit scenarios. Verify remaining broker transport and state guards before changing policy. Keep unknown-trigger refusal and reduction paths intact. Map to existing execution/protection reconciliation findings; no new canonical count.

Prior four reported targeted probe batches 31 (14 pass, 17 fail); latest ten (8 pass, 2 failed proposed invariants). Cumulative reported targeted comparisons 41 (22 pass, 19 fail), not overall regression rate and not all failures proven bugs. Earlier results not rerun in this turn.

## Mode-specific acceptance evidence matrix (active originators only)

Verified source declaration in lane_registry.py: five SuperTrend and five Snapback LIVE_MINIMUM lanes, not live authorization. Gamma scenarios in historical report are research configurations, not evidence of live support across all horizons. Price Rules documented live-only exact long index option plans, NFO/BFO NRML; no generic five-mode declaration. Do not manufacture lane counts or economic performance.

| Originator / mode | Historical report evidence (not corrected replay) | Required mode-specific acceptance beyond shared G0–G9 | Status |
|---|---|---|---|
| SuperTrend ultra | OOS 985, -2.96 bps mean | 1m closed HA, 20m deadline; minute/tick execution and fees | Not verified |
| SuperTrend scalp | OOS 250, -1.47 bps mean | 1/3/5m, 90m, daily caps and partial-stop resize | Not verified |
| SuperTrend intraday | OOS 85, -4.82 bps mean | 5/15/30m, 15:20 deadline, no carry; exact close/cost proof | Not verified |
| SuperTrend overnight | OOS 24, -13.79 bps mean | 30/60m, listed expiry, 3-session limit, no closed-session gap; broker stop | Not verified |
| SuperTrend swing | OOS 24, -22.41 bps mean | 60m, session deadline, trailing/expiry; crash-safe calibration | Not verified |
| Snapback ultra | 8 option contracts, 190 trades, INR 19944 modeled execution net | 1m reversal, 20m deadline, causal synchronized candles and actual costs | Not verified |
| Snapback scalp | 8 contracts, 190 trades, INR 19630 modeled execution net | 1/3/5m reversal, daily-loss/cooldown/cap, partial fills | Not verified |
| Snapback intraday | 11 contracts, 0 trades | 5/15/30m, warmup, refusal waterfall, intraday deadline | Not verified |
| Snapback overnight | 9 contracts, 0 trades | 30/60m, expiry/gap and 3-session limit, actual option data | Not verified |
| Snapback swing | Modeled gate-on/no-hedge 69 trades, INR 323144 one-lot aggregate | Daily signal, paired hedge fills, margin, separate modeled and observed evidence | Not verified |
| Gamma auto | One signal, INR -530.4 | Resolve actual hold policy and ENTRY eligibility; exact contract/OI/quote evidence | Not verified |
| Gamma ultra | Same signal, INR -1362 | Verify live support/refusal, no assumed parity | Not verified |
| Gamma scalp | Same signal, INR -1362 | Verify live support/refusal and protection | Not verified |
| Gamma intraday | Same signal, INR -1362 | Entry cutoff, actual depth/funding, broker stop/exit, forced flat | Not verified |
| Gamma overnight | Same signal, INR 3469.2 | Prove carry eligibility or explicit refusal; not evidence of positive expectancy | Not verified |
| Gamma swing | Same signal, INR -530.4 | Verify declared capability/refusal and calendar | Not verified |
| Price Rules manual/conditional | No comparable strategy replay verified | Revision/account/condition, one-shot dispatch, partial exit 25/50/75/100, owned GTT cancellation/recovery | Not verified |

Sources pinned main: [SuperTrend mode report](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/supertrend_mode_sweep_2026-10-22.json) (3 bps modeled costs; all five accepted=false; underlying returns, not option account returns); [Snapback mode report](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/snapback_timeframes_backtest_2026-10-22.json) (observed option candles with modeled fills; no-trade is not proof of no opportunity); [Gamma report](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/gamma_modes_backtest_2026-10-21.json) (15 listed sessions, one signal reused across six cases, incomplete coverage, 1% each-leg slippage and INR60 fixed charge); [Price Rules](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/price-rules.md). These are historical reports; no new market replay, no new actual realized returns.

Shared acceptance for every applicable row: immutable data/config identity, causal chronology, exact contract, no unauthorized exposure, partial-fill delta/idempotence, loss budget/margin/costs, stop ownership, reconciliation/recovery, per-tenant isolation, marked vs realized results, statistical sufficiency, exact-head integrated tests. 17 assessment rows, not 17 live lanes; none verified. Per-mode complete A–Q reports and live Arc To-do reconciliation still pending. No executable changes, no merge, deployment or production orders.

## Continuation — Price Rules monotonic projection and Gamma protection quantity

The actual uploaded sterlingaudit.docx was reopened at /mnt/data/sterlingaudit.docx. Section 3 explicitly prohibits implementation, risk changes, merge and deploy; documentation-only audit continues. Latest main b535eca9bbcfc840f6f421404b0b447d9b925552 and implementation heads #830 5ffff987fc56800630b7bdcfaf061f6c912d8709, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e were independently read back unchanged; draft and unmerged.

Executed 11 controlled assertion comparisons via Python, **5 passed, 6 failed**. These are actual isolated source-fragment executions, not full repository imports or broker tests. Price Rules observe() exact function copied from #833 price_rules.py blob 3657b5ba359dc5caf0ce8da4a5d5792b97cf74c9, length 2322/FNV-1a d6d11e55 verified. Mock journal/ledger return actual interface-shaped outcomes, store is in-memory, order verifier and timestamp parsing stubbed; no claims of actual SQLite/journal integration. Initial harness attempt incorrectly used asyncio.run in an active loop, never executed target coroutine; discarded completely. Corrected top-level await run supplies the results below. Gamma _ensure_protection tighter-stop branch from gamma_move_runner.py blob af234674b48be5086593b9e04739296d544743ab, length 480/FNV-1a 25fc6794 verified; wrapped with a sentinel to distinguish early return from continuing to modification. No elapsed test time measured.

| Probe | Required | Observed | Result |
|---|---|---|---|
| Price Rules older entry, current 100 @120 COMPLETE; incoming 50 @110 OPEN; journal accepted=False | 100 @120 COMPLETE | 100 @110 OPEN | FAIL |
| Older exit with same fields | 100 @120 COMPLETE | 100 @110 OPEN | FAIL |
| Ledger returns reconciliation_required=True, no canonical intent (e.g. trigger child) | stop before projection | no exception; one projection | FAIL |
| Duplicate unchanged entry observation; revision 3 | stable revision under proposed no-op invariant | revision 4 | FAIL |
| Journal reconciliation_required=True | refuse, no projection | refused, no projection | PASS |
| Valid advancing fill 50 @110 OPEN -> 100 @120 COMPLETE | 100 @120 COMPLETE | same | PASS |
| Duplicate cumulative SELL 100 | no quantity double count | remains 100 | PASS |
| Gamma existing tighter stop 90, planned 80, position/trigger 50/50 | keep tighter stop | True | PASS |
| Same stops, current quantity 100, trigger qty 50 | do not report fully protected; continue to quantity reconciliation | True | FAIL |
| Same stops, current qty 50, trigger qty 100 | do not report fully protected; continue to quantity reconciliation | True | FAIL |
| Planned stop 95 > old stop 90, qty mismatch | continue to modification path | continues | PASS |

CV-14 P0 candidate finding (related to ARC-RCA-012 execution/ledger lifecycle): observe() checks journal.reconciliation_required but not observation.accepted or journal authoritative cumulative fields; then preserves max quantity while overwriting price/status from raw older history. order_journal._observe_order explicitly classifies lower cumulative quantity as benign older_cumulative_observation, accepted=False. Journal can reject older evidence without quarantine. Thus the fragment can combine a newer quantity with older price/status and project journal events based on inconsistent data. Potential gross cost/realized P&L and terminal-state regression; downstream consumer effects and actual reachability need integrated tests. Example fixture cost basis 100*120=12000 vs 100*110=11000 (1000 difference), not actual financial loss.

CV-15 P0 candidate finding (same lifecycle family, distinct quarantine propagation): fill_ledger.record returns Applied with reconciliation_required derived from inventory; it may return quarantine rather than raise, including identity conflict and cumulative-value correction. Price Rules observe() discards return and then mutates local plan and calls project_journal. Child-stop observations can have no canonical intent and skip earlier journal check. Reproduced at stubbed return boundary; strict store validation/canonical safety and shared ledger quarantine may prevent subsequent orders, so no actual unauthorized order claim. Acceptance: inspect and honor durable ledger verdict before projection; retain uncertainty and monotonic authoritative evidence; test both child and canonical observations with conflict, stale, duplicate and crash outcomes.

CV-16 P1 candidate finding (ARC-RCA-055 revision workflow): exact duplicate increments revision even when durable facts unchanged. Reproduced. Proposed no-op revision invariant requires owner confirmation; revision can intentionally count observations, but confirmation/editor should not use a volatile polling counter as configuration revision if it invalidates reviewed plans unnecessarily. Distinguish config/state/evidence revisions and test normal polling during user confirmation. No actual UI failure established.

CV-17 P0 candidate finding (Gamma partial-fill/protection family ARC-RCA-012/049/050): _ensure_protection early returns True when old broker stop is tighter than proposed stop, without requiring gtt_qty==quantity. This preserves a valid no-loosening invariant but can report protection success with stale size (both under- and over-coverage). Source _protection_due checks quantity mismatch elsewhere; _ensure_protection still returns early on this branch. Require retain tighter trigger, verify/resize exact owned remainder, fresh broker inventory and account, pending exit fences, no competing stop; prove actual callers cannot treat stale quantity as confirmed protection. Existing move_stop inventory and broker guards remain; no claim of actual over-sell.

Prior five reported targeted batches 41 (22 pass, 19 fail); current 11 (5 pass, 6 fail): reported cumulative 52, 27 pass, 25 fail. Earlier batches not rerun and these are not full regression statistics. CV IDs supplement existing canonical categories; no claim of 17 independent new bugs. Keep 61 canonical records pending deduplicated reconciliation; no G0–G9 gate fully verified. Full exact-checkout regression, live runtime, authenticated Arc To-do, actual historical corrected replay and release remain unverified. No executable application changes.


## Continuation — Snapback hedge and shared reconciliation boundaries

Reopened uploaded sterlingaudit.docx at /mnt/data/sterlingaudit.docx (544 paragraphs); paragraphs 41,57,471,511,541 retain audit-only scope. PR #831 pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e, both draft. No executable application changes.

Executed `python /tmp/arc-audit-1125-snapback/probes.py` in an isolated container: **12 checks, 6 passed, 6 failed**. Four source fragments matched exact remote FNV-1a and character counts: snapback_reconciliation.py blob 2a7b5e731fe90b4754e35f735dec900e80ac08d2, _int 124/7b257b02 and protection comparison 1047/d62d6f7f; snapback_dispatcher.py blob 9f12f9a32c57d94c92db41e2b659d97685d4cadf hedge_incomplete 1420/defcd04f; snapback_live_positions.py blob 257221b629549c0763be13d534c9d787293c47ce has_hedge 109/d3144659. Stubbed module imports, in-memory plans/book and protection callbacks; no repository import or broker interaction.

| Probe | Expected | Actual | Result |
|---|---|---|---|
| ACTIVE stop qty 100, broker 100 | clean for this check | clean | PASS |
| ACTIVE stop qty 50, broker 100 | mismatch | clean | FAIL |
| ACTIVE stop qty 150, broker 100 | mismatch | clean | FAIL |
| RECONCILING stop qty 100 | mismatch | mismatch | PASS |
| No hedge, plan target 100 | incomplete | incomplete | PASS |
| Hedge 25, target 100 | incomplete | not incomplete | FAIL |
| Hedge 100, target 100 | complete | complete | PASS |
| No planned hedge | not incomplete | not incomplete | PASS |
| Missing in-flight lister | fail closed | not incomplete | FAIL |
| Whole quantity string 100 | 100 | 100 | PASS |
| Fractional string 100.5 | reject | coerced to 100 | FAIL |
| Malformed string bad | reject | coerced to 0 | FAIL |

CV-18 P0 shared reconciliation: ACTIVE label is checked, quantity returned by protection callback ignored. Also callback is symbol-only, while broker inventory is keyed exchange/product/symbol; source _protection_state searches positions by uid/symbol without account argument. For SuperTrend it substitutes position qty, not confirmed trigger qty. Snapback live position protection_pending property separately demands actual id, positive stop, exact remaining quantity. Canonical/live admission and fresh broker checks may catch mismatches; no end-to-end bypass established. Require exact account, exchange, product, symbol, trigger ownership, side and quantity and fresh broker state; no clean result for incomplete evidence. Reproduced quantity check boundary; identity ambiguity source-level only.

CV-19 P0 hedge completeness: has_hedge means nonempty symbol and any positive qty; hedge_incomplete excludes positive partial hedge and returns false for missing lister. Fixture target equals assumed required hedge, not proof that original target is always correct after partial option fill. Actual executor scales planned hedge to confirmed option fill and checks exact hedge_qty mismatch (lines 966–1100); downstream stop_new_entries/reconcile controls exist. No proven admission bypass. Require durable scaled required target vs confirmed quantity, incomplete evidence as explicit blocker, preserving hedge reduction/recovery.

CV-20 P0 quantity parsing: _int converts fractional to truncated integer and invalid string to 0 in shared reconciliation. The direct local parser failure is reproduced, not a full account reconciliation result. Inputs must be strict finite whole quantities, typed invalid evidence; no silent zero or truncation. Test malformed, bool, NaN, infinity, fractional, missing fields, large ints; preserve signed short hedge identity.

Cumulative reported targeted probes 64 (33 pass,31 fail), includes earlier 52 not rerun. Not overall app pass rate. No new acceptance gate passed.

### Supplemental CV-to-canonical crosswalk (deduplication pass)

These are investigation-family links, not a declaration that every candidate is identical to an existing root cause. Preserve distinct acceptance subcases, 61 canonical records unchanged until formal classification; no arbitrary addition or closure.

| CV | Canonical parent(s) | Distinct acceptance subcase |
|---|---|---|
| 01 | ARC-RCA-015/020 | Expiry price availability and event timestamps |
| 02 | ARC-RCA-007/059 | Direction configuration parity |
| 03 | ARC-RCA-007/059 | Frozen canonical strategy identity |
| 04 | ARC-RCA-049/033 | Quote age at final send |
| 05 | ARC-RCA-033/029 | Explicit INR vs percentage precedence |
| 06 | ARC-RCA-005/058 | Exact candidate and integrated regression |
| 07 | ARC-RCA-015/020/059 | Require scheduled observation only for surviving exposure |
| 08 | ARC-RCA-018/013/022 | Terminal marks distinct from completed results |
| 09 | ARC-RCA-012/030 | Durable exit delta and residual |
| 10 | ARC-RCA-030 | Idempotent durable calibration and recovery |
| 11 | ARC-RCA-038 | Tenant/account/track sample identity |
| 12 | ARC-RCA-012/041 | Storage account collision boundary |
| 13 | ARC-RCA-012 | Protection and exit serialization |
| 14 | ARC-RCA-012/017 | Monotonic price/status/quantity projection |
| 15 | ARC-RCA-012 | Quarantine verdict propagation |
| 16 | ARC-RCA-011/055 | Observation versus configuration revision |
| 17 | ARC-RCA-012/049/050 | Tighter stop with stale quantity |
| 18 | ARC-RCA-012/041 | Quantity-aware, account-qualified protection reconciliation |
| 19 | ARC-RCA-012/029 | Confirmed hedge completion relative to scaled target |
| 20 | ARC-RCA-012/002 | Strict broker quantity evidence |

No live To-do synchronization verified. No changes to actual trading rules or promotion policy. Exact checkout, complete A–Q per-mode reports, authenticated runtime, historical corrected replay and independent release approval remain pending.


## Continuation — CV-26 causal volume mode selection and CV-27 provider identity review

Pinned #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, unified_engine.py blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. Executed actual local command `python -m pytest -q -s test_volume_causality.py --tb=short` in /mnt/data/arc-audit/20261125-final: **2 failed, 4 passed in 0.10s**. Exact copied fragments checked before execution: calculate_atr 373/ddf1d5a0, has_vol+volume 139/2c424f15, directional branch 696/7e3efcc9 (character count/FNV-1a). Wrapper sets the original price series and executes the unchanged branch; actual pandas ATR, rolling and boolean operations, no indicator stubs; not a full engine import.

| Test | Observed | Acceptance |
|---|---|---|
| 21-bar zero-volume long breakout prefix; append one future positive-volume bar | Prior signal True -> False | FAIL |
| Same short breakdown | Prior signal True -> False | FAIL |
| Append zero-volume future bar, long and short | Prior signals identical | PASS x2 |
| Prefix already has positive-volume observations, append positive-volume bar, long and short | Prior signals identical | PASS x2 |

CV-26 (P0 research causality; ARC-RCA-007/019/020): has_vol uses .any() across the whole supplied tape; adding future positive-volume evidence changes the branch selected for earlier rows. Prefix fixture consists of 20 flat OHLC bars (100 open/close, high 101 low 99, volume 0) followed by breakout (100,113,98,112,0) or breakdown (100,102,87,88,0). Append a same-price future bar with volume 100. This is an actual noncausal change of earlier directional signal, not market profitability evidence; common has_vol and fallback VWAP also affect Adaptive Edge surrogate but its signal outcomes were not executed here. The entire strategy may intentionally refuse unavailable volume; any allowed proxy must be explicit and causal, never future-dependent. Test all prefixes, missing/zero/mixed volume and explicit provider capabilities. Not an active live directional engine failure.

CV-27 (P0 source review; ARC-RCA-001/002/009/019/020/041): #830 backtest.py still maps NIFTY 50/NIFTY to NIFTY-I and similar index aliases for TrueData; exact economic instrument and provider symbology not verified, potential continuous-futures proxy vs spot. It uses get_active("default") rather than the request user; Kite history uses app.state.kite_client. This might be intended shared market-data entitlement, not demonstrated data leakage. Source returns provider labels but not exact returned contract identity, bar coverage, candle closure or observed provider receipt; merely >=20 finite monotonically timed candles is insufficient. Require explicit provenance (provider, authorized account/market-data scope, requested/resolved exact symbol and vehicle, timestamps/coverage, data version, complete-bar validation, typed refusal); no claim of actual wrong instrument or privacy breach. Candidate has removed synthetic generation and Kite wrong-symbol fallback in inspected path; no closure claim.

Provenance erratum: earlier expiry section incorrectly listed backtest.py blob 727e2483cdabea617dcf864c5c0889e6463b29cc. Direct current readback at the same immutable #833 head verifies f7d4c04460ae99f63cdba51ee445871b52021fa6; corrected the reference in that section. Prior fragment evidence not rerun; full function hash discrepancy remains as originally qualified.

Current reported targeted probe batches: earlier 83 (46 pass /37 fail or mismatch), not rerun; new 6 (4 pass/2 fail) -> 89 (50 pass/39 fail or mismatch). These counts are reported comparisons across different isolated scopes, not full application regression or independent defects. CV-26/27 are additional evidence subcases linked to existing 61 canonical investigation records; no automatic count inflation. No executable application changes.
