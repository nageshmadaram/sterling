# Arc consolidated candidate — 25 November 2026

Status: **NOT RELEASE CERTIFIED**. No live or production change.

Main base: `b535eca9bbcfc840f6f421404b0b447d9b925552`. Selected accumulated stack: `b0ac8268c693bb52c49cfebb42606aec15495c72` (#860), 149 commits ahead of main, 103 changed paths. The stack includes the #834 baseline and #837–#860 continuation. Siblings #835 and #836 remain open and are not superseded by assertion.

## Sibling reconciliation

Exact blob comparison: both siblings have 22 changed paths byte-identical to the selected stack. Their 12 distinct additional paths are preserved in this candidate; three test files were adapted to current provider, candle, or UI contracts. Historical sibling documents are historical evidence, not current test results.

- #835: `backend/tests/api/test_kite_history_boundaries.py` (adapted)
- #835: `backend/tests/engines/test_adaptive_edge_backtest_parameters.py` (original blob retained)
- #835: `backend/tests/engines/test_unified_backtest_request_validation.py` (original blob retained)
- #835: `backend/tests/engines/test_unified_candle_evidence.py` (adapted)
- #835: `backend/tests/engines/test_unified_signal_causality.py` (original blob retained)
- #835: `backend/tests/services/test_reservation_projection_capital.py` (original blob retained)
- #835: `docs/qa/2026-11-25/arc-implementation-tracker.md` (original blob retained)
- #835: `frontend/src/components/backtest/__tests__/UnifiedBacktestPane.test.tsx` (adapted)
- #836: `backend/tests/services/test_acknowledged_exit_evidence.py` (original blob retained)
- #836: `backend/tests/unit/test_arc_projection_capital.py` (original blob retained)
- #836: `backend/tests/unit/test_shared_risk.py` (original blob retained)
- #836: `docs/qa/2026-11-25/arc-integration-evidence.md` (original blob retained)

Shared divergent paths requiring semantic review (not silently replaced):
- `backend/app/api/v1/endpoints/backtest.py`: #835, #836
- `backend/app/engines/backtest/unified_engine.py`: #835, #836
- `backend/app/schemas/backtest.py`: #835, #836 — selected-stack source patched; remaining semantic comparison required
- `backend/app/services/canonical_fill_reconciliation.py`: #835, #836
- `backend/app/services/kite_engine/order_journal.py`: #835, #836
- `backend/app/services/kite_engine/service.py`: #835, #836
- `backend/app/services/shared_risk.py`: #835, #836
- `backend/tests/api/test_unified_backtest_api.py`: #835, #836
- `backend/tests/engines/test_unified_backtest.py`: #835, #836
- `backend/tests/services/test_exit_settlement_evidence.py`: #835
- `docs/ai/pending-tracking-updates.md`: #835, #836
- `frontend/src/components/backtest/UnifiedBacktestPane.tsx`: #835, #836 — selected-stack source patched; remaining semantic comparison required
- `frontend/src/types/backtest.ts`: #835, #836
- `backend/tests/unit/test_backtest_sim_alignment_20261101.py`: #836

## Corrections in consolidation

- Restore Adaptive Edge request-boundary parameter validation and version-alias normalization without reverting historical lot provenance or later response schema.
- Restore client-side numeric admission validation and input labels for single-instrument replay.
- Match Monte Carlo method labels to actual response provenance and simulation count, rather than claiming funding-aware blocks for legacy payloads.
- Adapt owner-bound history test fixtures; align missing/duplicate timestamp assertions with current engine; absent volume remains absent rather than fabricating an observed column.

## Verification / release gates

Readback and exact Git comparison are repository integrity evidence, not tests. No integrated test execution is claimed. The existing CI and Regression Gate target main, so this candidate is opened directly against main as a draft. Existing cloud workspace was hibernated; it was not activated. No new charge or live broker action authorized.

On an isolated disposable checkout, run existing CI commands (backend compile and pytest, frontend generated media styles, typecheck, Vitest, build, and regression gate). Capture actual collection counts, failures, environment, SHA, and log artifacts. Do not run against production DB or credentials. Resolve every divergent path and update the canonical issue register before claiming completeness. Do not merge, deploy, or enable trading without applicable release gates.

Actual strategy profitability, cost settlement and cross-store crash recovery remain uncertified.


## Consolidated continuation checkpoints

The following commits are on the same draft PR #861. These are source-level repairs, not integrated test results.

| Commit | Source repair | Verification |
| --- | --- | --- |
| 88e2dee5 | Strict dynamic-mode admission and frontend request type parity | GitHub readback; regression cases not executed |
| 24ed9cb5 | Contradictory broker field aliases, zero-fill pricing and cancellation authority | GitHub readback; regression cases not executed |
| 1b3b2195 | Timestamped capital evidence and account holds rechecked inside submission claim | GitHub readback; regression cases not executed |
| b3ce5bcc | Strict broker ACK identity; quarantined replay; account-bound recovery and persistent uncertainty fences | GitHub readback; 13 regression cases added, not executed |
| 9c072da8 | Strict shared risk commitment, reservation JSON and lot-sizing evidence | GitHub readback; 20 regression cases added, not executed |

The reservation-first inventory read order and terminal-fill hold through exact-version projection acknowledgement were confirmed in source. Cross-store crash injection, durable recovery under I/O failure, stale process fencing and actual broker reconciliation remain unverified. No claim that all 14 divergent paths or 61 canonical records have been closed.

Six workflow runs on 1b3b2195 reported failure; their root causes are unverified. At the initial readback of 9c072da8, no PR-triggered workflow runs were returned. Neither is a green regression result. Do not advance a readiness gate based on these observations.

Remaining work should proceed as a single consolidated implementation and regression campaign, preserving the candidate branch and the original canonical issue register. In particular: complete semantic comparisons for the remaining overlapping files; verify cross-store recovery, identity and stale-fence behavior with fault injection; execute full backend/frontend suites and investigate actual CI failure logs; verify authentic historical datasets, cost settlement and paired out-of-sample research before making strategy-effectiveness claims. Keep live trading and production release unchanged.


### Next source repair batch

- `ef2b393d`: exact signed broker reduction quantity validation; contradictory quantity aliases, malformed rows and duplicate inventory buckets refuse; virtual simulation must verify its actual book. Generic protection checks current registry under its lease and refuses existing protection or an exit/entry in flight. Added eleven reduction cases and an existing-protection assertion. Final transport-side fresh reduction proof, complete GTT quantity lifecycle and cross-store failure injection remain open.
- `194c5ad5`: single-instrument SuperTrend shares strict bounded walk-forward parameters, legacy universe flag requires boolean, EMA rejects full-universe requests, and generic strategy catalog identifies research proxies instead of live parity. Added fourteen parameter/API cases. No economic improvement or integrated runtime pass claimed.
- CI on `8c7e4d4a`: six workflows completed with failure. [CI run 45673833762](https://github.com/nageshmadaram/sterling/actions/runs/45673833762); Python 3.13 backend job 139415943472, Vitest job 139415943524, and frontend type-check job 139415943122 each returned HTTP 404 BlobNotFound on log retrieval. Actual failure cause remains unknown. Existing cloud workspace remains hibernated. No paid workspace activation, real trading or production change.
- Continue from the remote head of #861; use the 61-record backlog as the completion contract. Prioritize a verified disposable test environment and fix actual failing tests before accumulating additional speculative edits. Do not claim release certification without all acceptance evidence.


### Recovery attribution continuation

- `38b517b8`: validate the recovery book shape, exact order identity and tag array before matching; validate every history row against the requested order before forwarding it to the general consumer. A malformed virtual book cannot establish absence; a tag-array-only lost ACK is forwarded with the exact canonical tag. Added eleven pytest cases (not run in the integrated application).
- Executed isolated Python probes against the exact two committed validation helpers (1440 characters; FNV-1a 109accb2): 13/13 passed, including nine malformed/conflicting cases and four valid cases. These probes do not exercise broker calls, SQLite, recovery fencing, or position mutation.
- All six workflows on `2b283f5f` failed. CI run 45675025138: Python 3.13 backend, Vitest and frontend type-check logs returned HTTP 404 BlobNotFound on 25 November 2026. Python 3.12 backend was cancelled. Root causes and integrated regression remain unverified.
- Next prioritize actual isolated full checkout and CI evidence; no claim of canonical backlog closure or release certification.


### Atomic virtual absence settlement

- `d452f662`: replace generic rejection on virtual-book absence with a transactionally conditional settlement of an unchanged UNKNOWN intent. The update requires the exact tenant/account, projection version, creation/update timestamps, no order ID, no fill, no quarantine and no projection pending. SUBMITTING cannot be settled on elapsed time; the absence age is measured from the last update, not merely reservation creation. No live broker absence settlement was enabled.
- Executed 18/18 isolated Python/SQLite probes against the two exact committed functions (length/FNV-1a: 1222/3ba70b8e and 897/7aff0266), using SQLite 3.46.1 with a disposable in-memory minimal schema and a transaction shim. Nine cases exercise the conditional SQL update; nine exercise eligibility. Five additional repository pytest cases are present but not executed. This is not full schema, process-concurrency, broker integration or crash-injection certification.
- CI run 45675923002 on `c2e06da5`: all six workflows failed; backend Python 3.12 cancelled. Backend Python 3.13 job 139423309755, Vitest 139423309723, frontend type check 139423308914 each returned HTTP 404 BlobNotFound on log retrieval. Actual causes remain unverified. No production mutation or release approval.


### Recovery certification and strict provider reads

- `d134b0b0`: startup recovery persists RECOVERY_REQUIRED before journal cleanup or replay; a missing broker client can no longer certify CLEAN. Live-like clients observe their order book even for an empty local journal; account/session changes prevent certification. Known foreign-account protection is excluded from the local account pending check; unbound protection remains conservative. Six new cases and one corrected old test expectation.
- `0ed6414b`: use strict order-book and position reads where the adapter explicitly supports the strict keyword, rather than permitting the Kite adapter's unavailable-to-empty normalization. Two new regression cases. Older adapters without the keyword retain their existing read contract.
- Verification: source commits read back on draft #861. Eight new regression cases and one updated expectation are not executed in the integrated environment. Complete external inventory matching, authenticated account/session integration, crash injection and release verification remain open.
- CI run 45676253115 on `05944a6c`: all six workflows failed. Backend Python 3.12 and 3.13, Vitest, frontend type-check and Docker smoke jobs failed; their failure causes are not certified. No deployment or live trading changes.


### Simulation equity and risk parity (ARC-RCA-031/037)

- `b86e9b4b`: use owner-bound virtual ledger equity (cash including realized P&L and charges plus freshly marked unrealized P&L), rather than reconstructing virtual equity from live broker opening balance and strategy-local P&L. Require marks for all currently observed open buckets after the awaited quote read. Refuse live-like SuperTrend entry on unreadable or nonpositive equity; retain legacy instant-paper behavior. Three regression cases added (not executed in this session). The original ST-03 opening balance correction was already present; this addresses the downstream accounting and admission gap. No real broker writes or changes to live policy.
- Individually mapped candidate coverage increases by two records relative to the 36-record dashboard reconciliation (38/61); these are not formal closures. Simulation full funding/lot-cap parity, stale quote and concurrent cross-process accounting tests, persistent drawdown behavior, and exact-head integrated regression remain open. No production certification claimed.


### Promotion governance and risk UI cap (ARC-RCA-058/032)

- `2f087f97`: canonical release permission explicitly rejects unsupported originator IDs instead of inheriting the Price Rules manual-plan exception. Promotion-policy documentation and Snapback readiness explanation distinguish historical waiver, AUTO-specific waiver, health readiness, and canonical release authority. Runtime G0–G9 identifiers are not the Arc audit's identically numbered gates. Six regression cases added; not executed. Actual authenticated deployment flags and permissions remain unknown. No flag, approval or live policy changed.
- SuperTrend Algo Trade risk input now reflects existing backend 0.1–2% cap, displays it before Apply, and normalizes finite edits at the draft boundary. Added one component test. No change to configured or backend risk policy.
- Candidate coverage mapped in the dashboard now 40/61 (38 prior plus these two). All 61 remain open for formal acceptance. Six workflows on `7fc3f3f9` failed; full exact-head regression remains unverified. No economic or production certification.


### Preset integrity and unsupported configuration (ARC-RCA-040/044/046)

- `8e2a942d`: production preset is an explicitly disclosed overlay, not whole-config replacement. It preserves unrelated settings and tighter existing numeric limits. Refuses armed AUTO or open SuperTrend positions. Rejects stale cached/persisted config and compares durable bytes under a SQLite writer lock before writing. Three regression cases added; not run. This is preset-specific CAS, not a complete revision/rollback system or a cross-process position fence; those remain open. Confirmation text discloses all overlay fields and no longer confuses bars with hours.
- Shared Snapback unsupported-configuration checks now include unimplemented PCR/OI/VWAP filters for non-swing lanes; dispatcher and plan producer use the same predicate, including manual entry, instead of having divergent refusal rules. Four regression cases added; not run. Unsupported filter algorithms are not implemented; they are explicitly refused. Full authenticated UI, activation, causal toggle fixtures and runtime parity remain open.
- Dashboard individually mapped candidate coverage 43/61 (40 prior + 040/044/046); no formal closure or release readiness claim. No production mutation.


### Diagnostics and retained candidate reconciliation (ARC-RCA-042/045/048/038)

- Gamma settings replace opaque reference identifiers with trader-readable descriptions of highest-open-interest selection, closed-candle setup, consolidation/ATR thresholds, OI tolerance and holding rules. Existing numerical settings and fixed invariants unchanged. Updated one test expectation and added one UI test; neither executed.
- Shared signal-board score tooltip identifies engine-specific heuristic scores as neither calibrated probability of profit nor win rate. Further score surfaces and opening-volume diagnostics remain to be verified.
- ARC-RCA-045 already has source-level candidate progress: `effective_adx_filter` preserves a legacy threshold below 25 or explicit enabled toggle; `SnapbackScalpSettings.tsx` discloses the effective semantics. No new ADX algorithm change made. Integrated boundary tests remain required.
- ARC-RCA-038 already has source-level candidate progress: `calibration.py` scopes canonical trade events by uid/account/transport mode/generation, checks event identity conflicts and excludes scoped samples from pooled history. `execution_lifecycle.py` verifies transport mode against the entry intent before scoped close. Legacy pooled and inferred-price fallback paths remain separate issues requiring further work; no isolation certification.
- Individually mapped coverage 47/61 (43 prior + 042/045/048/038, two new repairs and two retained source mappings). All formal acceptance remains open. No production changes or new permission.


### Risk attestation, deterministic replay and control documentation (ARC-RCA-043/008/035)

- Entry bridge now refuses fractional/boolean quantity, malformed/nonfinite prices, nonfinite commitment and nonfinite available capital before canonical submission. A priced BUY reserves at least its limit-price notional. Thirteen regression cases added; not executed. A strategy-generated RiskApproval remains an attestation, not independent risk-engine certification; independent canonical account, release, capital and safety constraints still apply. Full request-bound risk evidence and transport integration remain open.
- ARC-RCA-008 retained candidate evidence: authentic-only backtest route refuses synthetic fallback; dedicated EMA route demands explicit Kite source; unified Monte Carlo uses local default_rng(42), reports seed, and has a global-RNG isolation test. Exact dataset/config repeatability and full replay comparison remain unverified.
- ARC-RCA-035: corrected simulation documentation of global HALT/master switch versus tenant-local halt and removed unsupported startup/weekly sensitivity sweep claim. No control flag, permission or schedule modified. Other stale evaluate() descriptions remain to be reconciled.
- Individually mapped coverage 50/61 (47 prior + 043/008/035), two newly addressed source/documentation records plus one retained mapping. All six workflows on f75585b3 failed; no full-regression or economic certification.


### Gamma entry diagnostics and Snapback mode transitions (ARC-RCA-051/047)

- Gamma arm now uses the board's entry_gate predicate and actual master-switch state after acquiring the client, and repeats it after network evidence reads. Unknown non-boolean transport modes are refused; the master entry switch applies to instant paper as well as live-like clients, consistent with canonical transport admission. Six parameterized regression cases added; not executed. Full board/arm parity across risk, position and broker evidence remains open.
- Snapback return-to-swing now resets incompatible inactive intraday timeframe and holding defaults consistently in backend validation and UI draft. The expiry range remains shared deliberately; UI discloses this rather than inventing unvalidated near-expiry defaults. Five mode-transition cases added; not executed. Independent per-lane persisted expiry profiles and authenticated save/reload acceptance remain pending.
- Candidate mapping 52/61 (50 prior plus 051/047). All 61 formal acceptances remain open. All six workflows on 79d06542 failed; CI run 45678607946 backend 3.13, type-check and Vitest logs returned HTTP 404 BlobNotFound. No production or live permission change.


### Backup verification and Simulation alert isolation (ARC-RCA-054/039)

- `345707d5`: malformed, missing or unreadable checksum/source evidence fails closed; restore verifies staged bytes against the captured SHA-256 before read-only SQLite integrity validation and atomic destination replacement. Six additional repository regression cases. The caller must still quiesce destination writers; this is not a multi-process restore fence or an atomic backup bundle publication change.
- Executed 9/9 isolated Python/SQLite cases using exact committed checksum/restore functions (length 2951, FNV-1a 98a68289), SQLite 3.46.1, disposable database files. Includes six malformed/mismatched checksum cases, missing checksum, substitution of a valid different SQLite file, and valid restore. No repository-wide pytest suite was executed.
- Simulation alert fixture now creates a persisted synthetic owner via the existing grant helper and isolates the broker-account registry; two regression cases require unavailable or revoked owner cutover routes to retain the virtual outbox without falling back to legacy chat. Existing routing code already resolves owner and suppresses duplicate virtual signals. This is test-candidate work, not evidence that the historical fixture failure has been reproduced or the new tests passed.
- Candidate coverage 54/61 (52 prior plus 054/039, including one test-only mapping); all 61 formal acceptances remain open. All six workflows on c397e2e4 failed. No production or live trading changes.


### SuperTrend authoring and refusal diagnostics (ARC-RCA-011/036)

- Authenticated POST/PATCH/reset configuration routes use a strict durable snapshot for validation and arming/risk permission checks, and a conditional SQLite write under BEGIN IMMEDIATE. Partial writes merge the current persisted config instead of stale local cache; concurrent change returns 409, unreadable configuration returns 503. Three regression cases added. This is server-side CAS; browser revision tokens, internal legacy writer convergence, actual user incident reproduction and cross-process runtime reload remain open.
- Readiness no longer reports NaN/Inf/bool capital as available or an unavailable effective daily-loss limit as healthy. Tuning description shows actual values, not hardcoded preset claims. Three regression cases added. Actual operator flags and authenticated runtime readback remain unverified.
- Six added cases not executed. Six workflows on ead66552 failed; CI 45679399523 backend 3.13, Vitest and type-check log retrieval returned 404 BlobNotFound. No production mutation or permission change. Candidate mapping 56/61, formal acceptance 0/61.


### Release scope and eligibility (ARC-RCA-010)

- Authenticated family operations now intersects legacy lane eligibility with canonical account-scoped release permission for the exact strategy and mode. Missing/ambiguous scope refuses displayed eligibility; a successful canonical scope cannot override a legacy safety refusal or unknown. Gamma and Price Rules have distinct gamma_native/manual_plan labels; manual-plan authorization alone no longer marks automation authorized. No actual permission, waiver or broker control changed. Six regression cases added, not executed. Runtime account identity, full UI rendering, archived simulation restrictions and all formal acceptance remain unverified.
- Candidate mapping 57/61 (all 57 engineering records have some candidate or test evidence; none formally closed). Remaining unmapped records 025/026/027/052 require authentic economic evidence, not artificial pass counts. All six workflows on 3df6ad98 failed. Exact-head regression is the immediate blocker; do not use this mapping as a release authorization.

- Executed 10/10 isolated Python checks against exact committed _bind_lane_release_permissions source (1245 characters, FNV-1a 353c6f79). Cases cover legacy true/false/unknown preservation, missing/duplicate/wrong strategy/wrong mode evidence, global denial, nonboolean permission and exact manual scope. No framework, authenticated API or full regression execution. Next priority: obtain actual exact-head test failure evidence and genuine historical/forward datasets, rather than treating candidate mapping as closure.


### Integrated verification checkpoint — work-record gate

- At `b35cded8` all six Actions workflows failed. Four queried workflows (45680135550, 45680135493, 45680135738, 45680135742) returned no artifacts. CI jobs returned no steps. Commit check-run metadata reports annotations, but the connector rejects the annotation endpoint (HTTP 400). Travis fallback build 279261125 was created/queued at inspection, not passed. Cloud box remains hibernated; no paid activation requested.
- Independently identified a definite metadata violation: the PR body lacks User summary, User detail, Why it matters, Validation, Delivery status and numbered Verification fields; the head commit lacks all required fields. This fails the checked-in work-record validator regardless of whether the runner actually started. Correct the PR and new head metadata, retain the pending tracker record (no saved ID fabricated), and update its branch/scope. No workflow, release rule or validation code weakened. This is not a diagnosis of the unrelated backend/frontend CI failures.


### Executed isolated regression reverification (26 November 2026 IST)

At `ff006fbd3b8817772974fad1729e93bdfa9f92ab`, retrieved and executed source functions locally in Python with matching length/FNV-1a fingerprints:

| Function group | Fingerprint | Executed result |
|---|---|---|
| work_record.py | 3835 characters / 21aed3aa | 6/6; corrected required fields with extracted matching pending record, old incomplete commit rejected, missing/duplicate pending record, fabricated ID, missing numbered verification rejected |
| _bind_lane_release_permissions | 1245 / 353c6f79 | 10/10; legacy true/false/unknown preserved, missing/duplicate/wrong strategy/wrong mode/global denial/nonboolean rejected, manual-plan exact scope |
| backup checksum/restore functions | 2951 / 98a68289 | 9/9; SQLite 3.46.1, six malformed or mismatched checksum inputs, missing checksum, valid different DB substituted during copy, successful valid restore |

25/25 isolated checks passed in this execution. These reverify existing functions and overlap prior recorded probes; do not add them to historical counts as unique tests. Backup checks used disposable SQLite databases and the copied SHA helper; the isolated exception class was supplied by the harness. Work-record checks used the matching extracted record, not the entire document or repository CLI; the prior independent metadata check parsed all 18 committed record blocks. No framework or integrated acceptance claimed.

Latest Actions runs on ff006fbd: seven failures (two Work record runs); CI 45680364870 job steps null. Retried logs for Work record 139438998568, type-check 139438989787, Python 3.13 139438990172, Vitest 139438990355: all 404 BlobNotFound. No new actionable runner evidence. No production changes, no paid cloud activation. Candidate mapping remains 57/61; formal closure remains 0/61. Further integrated work requires an authenticated disposable checkout or accessible actual test failure evidence; economic validation requires authentic data.


### Executed capital-evidence regression (ARC-RCA-056/036)

At `c3f8f6e5`, reproduced seven failures in ten isolated Python cases against the retrieved exact available_fo_capital/_num source block (699 characters, FNV-1a de737659). A zero live_balance was replaced by stale positive cash; bool, NaN, infinity, negative and null evidence were accepted or misinterpreted. Corrected the parser to prefer a present live_balance even when zero, permit cash fallback only when live_balance is absent, and accept only finite positive nonboolean values. Executed the identical ten cases against the replacement block (927 characters, FNV-1a 9182be82): 10/10 passed, before 3/10. Added the same ten cases to the repository test module; full pytest execution pending. This isolated harness used a margin-reader double, not a broker or full execution pipeline. Other callers and legacy instant-paper fallback require separate integration verification. No risk limits or live settings changed.

Six Actions workflows at c3f8f6e5 failed. Mapping remains 57/61; formal closure remains 0/61. No economic certification.


### Executed capital fallback convergence (ARC-RCA-037/043/056)

At `a0a08ee3`, executed the exact retrieved canonical available_entry_capital function (1069 characters, FNV-1a 1211c44f) with margin-reader and broker-balance doubles: 7/14 passed, 7/14 failed. Reproduced zero/invalid virtual margins overridden by positive fallback, boolean capital, duplicate equity rows, prefix-only asset match and malformed non-list balances. Replacement (1396 characters, FNV-1a 02036fd5) passed the same 14/14 cases including expected fallback call counts. The harness supplied the unchanged is_instant_paper/is_simulated predicates and did not access any broker. Virtual and live clients now refuse fallback; legacy instant paper requires one exact equity balance and finite positive nonboolean amount. Intraday capital reader delegates to the same contract. Fourteen parameterized repository cases cover both bridges (28 reader invocations); repository pytest and actual Intraday execution remain unverified. No settings, limits or permissions changed. Six workflows on a0a08ee3 failed; formal closure remains 0/61, candidate mapping 57/61.


### Intraday submission convergence — executed isolated regression (ARC-RCA-043/056)

At `f8d1d017`, executed the exact Intraday submit_entry function (2431 characters, FNV-1a dde2deff), canonical submit_entry (3781 / ded15d46), and exact_quantity module (641 / 21836c35) in a Python harness with mocked capital reader and canonical submission, using SimpleNamespace request/result/approval doubles. Before: 1/14 passed, 13/14 failed. Eleven malformed requests reached the mocked submission; two raised ValueError after capital read. This does not establish broker acceptance or a bypass of downstream guards. Replacement wrapper (971 / 1a67f2f6) delegates to the unchanged shared canonical submission; 14/14 passed under identical inputs, including zero capital reads and zero submissions for all 13 invalid cases. Valid 75-unit BUY retained generation A400.1:pivot_break, MIS product, sub-strategy and INR 7500 commitment. Thirteen repository test cases added; existing test mocks retargeted to shared authority. Repository pytest remains unexecuted. Six Actions workflows on f8d1d017 failed. Candidate mapping 57/61; formal closure 0/61. No production, broker, risk-limit or permission changes.


### Protective inventory verification — executed isolated regression (ARC-RCA-012/033/041)

At `f2d0a482`, extracted the exact broker-read/inventory parsing block from verify_protection_inventory (2405 characters, FNV-1a 468e94e4) and whole_quantity (439 / cb4bd69e). Executed both old and proposed blocks in a Python async harness returning the parsed product buckets or refusal; broker readers were doubles. Before 9/21 passed, 12/21 failed: duplicate buckets, contradictory aliases, null primary quantity, contradictory size, malformed row, missing/null net, raw list, missing quantity/product, overflow and non-strict read. After 21/21 passed (2942 / 8a3fbb36), including valid signed inventory and typed legacy adapter. This tests the read/parser block, not the complete protection/GTT operation. Seventeen repository cases added (13 invalid books, strict read, two signed alias cases, typed fallback); integrated pytest remains unexecuted. Raw clients must supply a net list; strict argument used where advertised. CNC holdings fallback and GTT lifecycle retained but not tested by this harness. No broker, live permission, risk limit or production mutation. Six Actions workflows on f2d0a482 failed; formal closure remains 0/61, mapped coverage 57/61.


### Executed settlement evidence regression (ARC-RCA-012/033/041)

At `69799f9c`, executed the entire exact stdlib-only settlement.py module (2505 characters, FNV-1a 96f22673) against 26 isolated cases. Before 18/26 passed, 8/26 failed: positive/negative quantity overflow, exponent overflow beyond journal bounds, object coercion, three malformed or timezone-ambiguous depository timestamps, and overflow in settled inventory. Replacement module (3269 / 4b4c50b5) passed 26/26 identical cases. Signed quantity bounds are checked before integer conversion using Decimal.copy_abs; valid integer/decimal quantities preserved. Date-only or valid broker-local naive timestamps accepted, offset-bearing or other unsupported forms conservatively refuse sale-authorisation proof while preserving settled inventory. Nineteen repository regression cases added; repository pytest and actual broker timestamp compatibility remain unverified. No broker, production, limits or permissions changed. Six Actions workflows on 69799f9c failed; mapping 57/61, formal closure 0/61.


### Acceptance-first checkpoint — economic receipt contract and formal closure register

At `282c030182357248601acfedb60a11ea6f553070`, reviewed the four historical economic evidence sources and all 61 canonical acceptance criteria. Added `arc-acceptance-closure-register.md` as an explicit acceptance worklist, not a release authorization. Recovered no current authentic datasets, forward outcomes, exact-head integrated pass logs or independent reviewer receipts. All economic and formal acceptance counts remain zero.

Executed the exact retrieved economic_acceptance.py source (4715 characters, FNV-1a 892524e8) in a local Python harness with the unchanged UTC timestamp helper. 4/20 passed, 16/20 failed against predeclared policy tests. Replacement (5464 / a6ae7e12) passed 20/20 identical cases. Required sample cannot be lowered below 60/300, confidence below 95%, drawdown ceiling above 10%; explicit quote coverage, zero unresolved exposure, positive 2x/3x and best-1%-removed expectancy required; boolean schema rejected. Seventeen repository regression cases added and shared synthetic receipt fixture updated. Existing G7 receipts missing the explicit fields will no longer verify on this candidate; require real reviewed evidence, not invented values. This is a stricter report contract, not proof of profitability or authentic source truth. No production flag, broker order, risk limit or current release approval changed. Six Actions workflows at 282c0301 failed; cloud box hibernated. Full repository pytest remains unexecuted.


### Authenticated local checkout and executed integration — 26 November 2026

Continued on PR #861 from `7bee1ef5`, source repair `89c8670e`. The prior checkout blocker is resolved. Actual locked dependency versions were verified locally; GitHub check annotations now definitively identify account billing/spending-limit failure before runner steps. See [current engineering continuation](../2026-11-26/arc-engineering-continuation.md) and its immutable logs for executed tests, initial failures, baseline comparisons and repaired fixture contracts. Historical isolated test counts above are retained, not newly summed. No independent closure, economic promotion or production action.


### Final grouped execution checkpoint

The [current continuation](../2026-11-26/arc-engineering-continuation.md#final-verified-development-checkpoint) contains the final selected disjoint backend groups: **15,007 passed / 30 skipped**, with source boundaries `b7eeed2c` and `84c84017` and unchanged application code. Preserved newer remote `473162cc` CSP repair; its frontend run has **4,065 passed / 31 failures**, all remaining failures reproduced on main. Build passes. Raw failures, subsequent corrections, final logs and hashes are committed. No standalone exact-head CI pass, formal closure, economic certification, merge or deployment is asserted.

## 26 November deployment continuation (supersedes prior pending-check status)

Full frontend **4096/4096 passed**; build/typecheck and **18 Chromium browser cases passed**. No backend source changed; prior grouped **15007 passed / 30 skipped** retained. Live tracker **f4b6a29494f7** recovered/read back. User explicitly waived CI/CD and independent review; neither is claimed passed. Deployment refused: host free storage below 2 GiB, rollback restore checksum failure, expired broker session, and backend source incompatibility with UI-only publication. No merge, restart, live-control change or deployment. Formal receipts **0/61**, economics **0/4** remain unaccepted; reviewer waiver does not fabricate receipts. See [current continuation](../2026-11-26/arc-engineering-continuation.md#26-november-development-deployment-continuation) and committed `arc-deployment-readiness/` evidence.
