# Sterling Arc — consolidated audit completion and evidence report

Date 25 November 2026. Input: uploaded sterlingaudit.docx (SHA-256 a18a7bc3ecd3aa35779097d4d4e5392045c373d06fd9da90eb207349b070555f, 544 paragraphs, 3 tables). Section 3 audit-only restrictions govern; Section 18 deliverables A–H, Section 20 completion criteria. This is the final consolidated report for the currently accessible evidence, not release certification or a claim of a completed full repository/runtime audit. All code and trading-state changes are prohibited in this continuation. Main independently re-read at b535eca9bbcfc840f6f421404b0b447d9b925552. Draft #830, #831, #833 already exist; none merged, none modified in this documentation continuation.

## A. Executive RCA — what is actually wrong and why

| Question | Evidence-backed answer | Limits |
|---|---|---|
| Unexpected signals | Unified research descriptions do not match actual native strategy math. SuperTrend two ST+EMA50 surrogate differs from triple ST/HA; Adaptive Edge native pipeline differs from simplified range/VWAP/ATR; CV-26 actually reproduces future volume altering earlier directional signal. Unsupported or legacy filter semantics and frozen identity mismatches also require proof. | No authenticated incident signal/config/time join. Do not infer every live signal is wrong. |
| Entries do not occur | Actual eligibility depends on release policy, tenant, selected strategy, session, evidence, risk, funding, protection and safety gates. Snapback has evidence/waiver rules; Gamma DTE swing refused; archived engines do not regain live scope via opt-in. Many refusals may be correct. | No current per-user runtime flags, refusal trace or actual broker submission evidence. |
| Exits differ | Causal stop/target ambiguity, expiry/deadline look-ahead, partial fill residual accounting, stale price/status projection, missing quarantine propagation and stop-size validation have source/isolated evidence. | Downstream canonical guards exist; actual broker incident reachability unverified. |
| Backtest vs real trading | Baseline synthetic/wrong-symbol fallback and modeled option premium, invented/ambiguous chronology, absent actual fillability, fee/margin and incomplete mode parity. Candidate loader/accounting changes are partial; CV-26, CV-27 and earlier boundary findings remain. | No newly corrected genuine historical replay. |
| Losses | Historical tested SuperTrend option wrapper 0/60 net-positive OOS, October underlying modes all negative mean after modeled cost; Adaptive Edge F102 zero directional calls in two recorded setups; Snapback modeled swing 198 OOS, 13.05% DD. Costs, decay, regime and sample sufficiency matter. | Historical studies are scoped, not proof of universal unprofitability, and not attribution of actual user losses. |
| Missing capability | Arbitrary custom strategy builder/create/edit/publish contract not established; built-in configuration exists. Main Price Rules lacks edit route; #833 candidate adds revision-bound edit, not verified release. Unified multi-scope now explicitly refused by #830 candidate, not implemented portfolio. | User authoring incidents remain REPORTED until actual UI/API/persistence/readback trace. |
| Risk semantics | Distinct stop-risk, commitment, margin, notional, allocation and loss measures. CV-05/21 reproduce policy differences; CV-22 approval binding source review. | Policy decisions require owner authorization; no change to risk caps or promotion criteria. |

Primary dependency: authentic instrument/time/data -> versioned configuration and causal signal -> eligibility/risk -> durable order/fill -> owned protection and exit -> marked/realized P&L -> economic inference. Bad upstream evidence contaminates downstream metrics. Correct software does not create an economic edge. Correct refusal is not a defect.

## B. Canonical issue inventory and reconciliation

- [Canonical master register](arc-master-strategy-issue-register.md): 61 unique investigation records, 23 P0, 26 P1, 8 P2, 4 P3. Not 61 independently open bugs. Original 78 aliases validated at exact line anchors in five original documents (76 required plus SG-17/18); no line mismatches in this recheck.
- [Expanded 22-field dossiers](arc-canonical-issue-dossiers.md): 61 records, 1,342 fields, with original evidence, scope, symptom, behavior/cause, classification, dependencies, acceptance and closure proof. Structural readback found all 22 fields in all 61 records; baseline source path verification against exact tree found no missing paths; directory-link correction made.
- [Candidate evidence](arc-implementation-candidate-verification.md), [authority/risk crosswalk](arc-execution-authority-risk-crosswalk.md), [prioritized investigation backlog](arc-prioritized-investigation-backlog.md): CV-01–27 are supplemental investigation subcases. CV-26 reproduced directional prefix noncausality; CV-27 provider provenance review. Related to canonical families, not 27 additional independent defects. No FIXED/VERIFIED closure asserted.
- Candidate source comparison is not a verified fix: #830 data path changes, #831 accounting/Snapback changes, #833 SuperTrend/Gamma/Price Rules changes. Current main unchanged. See dossiers for each row's current candidate status. Historic-only rows remain historic/unknown where not revalidated.

## C. Strategy readiness and inventory

- [Active A–Q assessments](arc-strategy-mode-aq-assessments.md): 17 records, 289 fields. Five SuperTrend, five Snapback, six Gamma historical research scenarios, one Price Rules manual/conditional. Gamma scenarios not authorized live lanes.
- [Exact-tree inventory and supplementary A–Q](arc-repository-strategy-inventory.md): recursive tree 649bbd6e71e7b2f1b897a84d4413b4ab2a0cb223, 5,870 entries, truncated=false. 28 supplemental records, 476 fields, all read back structurally. Total 45 assessment records/765 A–Q fields. Includes native Gamma trigger axes, EMA four modes, archived adaptive/intraday/opening, advisory Navigator, unified research surrogates, challengers, historical ORB, legacy Syndicate and Astro. Mode/interval/config axes explicitly separated; cross-product combinations not claimed independent live lanes or fully tested. Runtime registration and any external/dynamic/custom rules unknown.
- Operational verdict for all active assessments: unverified, with specific source/local boundary defects. Economic verdict independent: insufficient or scoped historical negative evidence; no authoritative corrected profitability. Archived and research capabilities documented separately, no expansion of active repair scope.

## D. Root-cause dependency map

```text
  authentic instrument, provider, time and completed observations (G0)
                           |
  versioned owner/config (G1) --> causal signal parity (G2)
                           |
  refusal evidence (G3) + risk/capital/funding (G6)
                           |
  journal/authority/fill/identity (G4)
                           |
  protective quantity, partial exits, recovery (G5)
                           |
  reconciled realized/marked equity/costs (G7)
                           |
  frozen OOS/forward economic evidence (G8)
                           |
  independent current authorization (G9)
```

[Authority/risk crosswalk](arc-execution-authority-risk-crosswalk.md) and [backlog](arc-prioritized-investigation-backlog.md) provide shared and strategy-specific source paths and dependencies. Active entry convergence and selected reduction/cancel/recovery boundaries traced; full exhaustive call graph, every endpoint and cross-process transport fence not attested.

## E. Acceptance specification

[Readiness acceptance specification](arc-strategy-readiness-acceptance-spec.md), individual A–Q reports and dossiers provide objective negative cases, per-mode requirements, failure states and dependencies for G0–G9. Exact integrated proof still missing for every gate. Documentary economic thresholds and historical owner waiver are preserved, not asserted to be current hard runtime policy; current effective flags unknown. Do not bypass or weaken any gate or prevent lawful reduction.

## F. Prioritized investigation backlog

[Six workstreams](arc-prioritized-investigation-backlog.md) assign all 61 IDs once: W0 evidence/release (4), W1 lifecycle/identity (8), W2 risk/funding (10), W3 data/causal research (19), W4 config/diagnostics (16), W5 economics (4). Original P0/P1/P2/P3 and classifications unchanged. Proposed sequencing is not implementation authorization.

## G. Audit evidence and limitations

Current remote recheck:
| Candidate | Pinned head | Ahead/behind vs main | Changed paths | Workflow failures |
|---|---|---|---:|---:|
| #830 | 5ffff987fc56800630b7bdcfaf061f6c912d8709 | 7/0 | 3 | 6 |
| #831 | f8ef31de48c10d2f143691eeb96d9bb4c672e219 | 21/0 | 11 | 7 |
| #833 | 861c05c1fcdf63112bfc9facca635c5bb11a5e6e | 29/0 | 16 | 7 |

57 commits total and 30 changed paths (disjoint compared path sets); not evidence of semantic compatibility. All three CI runs have no artifacts in returned first page:
- https://github.com/nageshmadaram/sterling/actions/runs/45584238660 — 7 failed jobs, 5 skipped.
- https://github.com/nageshmadaram/sterling/actions/runs/45593534443 — 6 failed, 1 cancelled, 5 skipped.
- https://github.com/nageshmadaram/sterling/actions/runs/45594585758 — 6 failed, 1 cancelled, 5 skipped.

36 named jobs total: 19 failed, 2 cancelled, 15 skipped; no pass reported on these lists. These are workflow/job statuses, not application test counts. Individual log reads job 139101647852, 139133590679 and 139137214589 returned 404 BlobNotFound; actual failure root cause UNKNOWN, not claimed billing. Previous reported full regression figures from other release branches not attributable to these exact candidates. No CI rerun or status mutation performed.

Local exact checkout retry `timeout 8 git ls-remote https://github.com/nageshmadaram/sterling.git refs/heads/main` exited 128: Could not resolve host github.com. GitHub connector read-only source works; no complete repository runtime in this container. Earlier cloud host access/wallet blocker remains unverified as resolved; no repeat handoff request. Actual Sterling runtime/database/account/production settings and broker evidence not accessible.

New executed evidence:
- `python -m pytest -q -s test_volume_causality.py --tb=short`: 4 passed, 2 failed in 0.10s. Source #831 verified three fragment lengths/FNV-1a. Actual pandas operations; zero to positive future volume changes earlier long and short signals True -> False. Controlled data, not market replay.
- Local harness SHA-256 1bace49f6e74e498d49f5f8b5117bf59b5c03a93ef52ac79d304df1e7d9f1f29; log SHA-256 7042ea83dff48e64f12d2f40214cbe10a1418fdd3d40c612cf613acf04ff6896. [Candidate verification](arc-implementation-candidate-verification.md) records fixture and exact expected/actual outcomes. Raw harness/log remain local audit artifacts; no executable repo file added.
- Earlier reported 83 targeted comparisons (46 pass,37 fail/mismatch) retained as prior reports, NOT rerun or independently re-certified here. With new 6, 89 reported comparisons (50 pass,39 fail/mismatch). Not overall application regression or independent defect count. Older fragment tests and candidate fixture additions are not full-import test proof.
- Corrected prior expiry blob citation after exact readback. Unverified policy hypotheses, conditional dependency stubs, historical and simulated evidence remain distinctly labeled.

## H. Arc To-do reconciliation

[Existing pending tracking updates](../../ai/pending-tracking-updates.md) retain two prior pending IDs for this same goal. Actual authenticated operator database unavailable; cannot search/create/update/read back the actual task. Do not create a third placeholder. Reconcile existing real task exactly once upon genuine access; preserve historical pending records and record authentic ID only after readback. **PENDING; no fabricated ID, no live task mutation.**

## Section 20 completion checklist

| Requirement | Current disposition |
|---|---|
| All discoverable strategies/modes inventoried | Expanded exact-tree/source inventory; runtime/dynamic/custom registration and full method-by-method coverage unverified |
| Previous registers ingested | Verified 78/78 alias anchors from five original source documents |
| Duplicates reconciled | 61 canonical records, aliases preserved, supplemental candidate crosswalk; distinct subcases retained |
| Confirmed vs reported symptoms | Documented with actual incident root cause unknown |
| Historical findings checked against current source where accessible | Partial: candidate and relevant source reviewed, all historical test/runtime revalidation not completed |
| Each strategy/mode assessment | 45 source-oriented reports, all A–Q fields populated; configurable interval cross-products not fully executed/individually runtime attested |
| Operational vs economic evidence separate | Documented |
| Dependencies and severity | Documented 61/61 in backlog |
| Every actionable finding acceptance | Documented 61/61 canonical, CV subcases in linked reports; no closure |
| Remaining unknowns | Documented known gaps; exhaustive discovery/runtime unknowns cannot be guaranteed |
| Consolidated document saved/read back | Index/dossiers/inventory saved and validated; final report and index readback required after this commit |
| Documentation PR correct evidence | Draft #829 must be updated with links, no merge |
| Live Arc To-do truthfully reported | PENDING, no actual saved ID |
| No forbidden changes during continuation | Documentation-only; prior implementation candidates unchanged; no live settings, orders, risk or deployment action |

## Final verdict

The accessible source-oriented documentation package now includes A–H with H explicitly pending, all 61 expanded dossiers, 45 individual source assessment records and a dependency backlog. The full audit cannot truthfully be declared complete: exact integrated regression and broker/host/market evidence remain inaccessible, historical/current-mode execution validation and exhaustive dynamic call graph are not proved. No G0–G9 gate fully verified. This is a consolidated evidence handoff, **not a recommendation to trade, merge, deploy, optimize or promote**. Further implementation requires explicit authorization outside the attached audit-only phase. Next evidence acquisition must use an authorized exact checkout and authenticated read-only runtime/To-do and data evidence; no request to repeat "continue" merely to restate these blockers.

## Superseding evidence checkpoint — CV-48 and portable rerun

25 November 2026, approximately 19:08 IST. This checkpoint supersedes older cumulative counts in section G without erasing historical evidence. The full audit remains incomplete; source-oriented documentation is consolidated.

- 61 canonical investigation records (23 P0, 26 P1, 8 P2, 4 P3), 78 original aliases, 45 source-oriented strategy/mode assessments, 48 supplemental CV subcases, 274 distinct reported targeted comparisons (160 pass, 114 fail/mismatch). Not an integrated test suite, independent defect count or verified profitability result.
- [Latest evidence reconciliation](arc-evidence-reverification-and-route-parity.md) links CV-48, source pins and route lot-size mismatch. The [Adaptive Edge](arc-adaptive-edge-causality-followup.md), [session/version](arc-session-version-consistency-followup.md), [chronology](arc-execution-chronology-followup.md), [input/funding](arc-market-data-integrity-followup.md), [option/partial exits](arc-option-valuation-partial-exit-followup.md), [statistics](arc-statistics-cost-followup.md), [lot/fees](arc-lot-cost-arithmetic-followup.md) and [comparison/bootstrap](arc-comparison-monte-carlo-followup.md) follow-ups preserve CV-28–47.
- Portable conversation artifact sterling_arc_evidence.zip SHA-256 b500a1e403f00ce32a66eeb6cb6ef00270e0716e0e140d0a40f485014e67df38. Includes original 11 harnesses, original logs, prior rerun outputs, requirements, SHA-256 manifest and a fresh aggregate runner. Executed aggregate runner: 185 reproduced comparisons, 110 pass, 75 fail; all 11 counts match recorded outcomes. First runner attempt misparsed a TOTAL line, corrected parser then reran successfully. Archive integrity check passed. Earlier 89 comparisons not rerun. No addition to cumulative distinct counts. Artifact provided in chat, not uploaded to repo.
- CI recheck: runs 45584238660, 45593534443, 45594585758 returned 36 jobs (19 failed, 2 cancelled, 15 skipped) and no artifacts on returned first pages. Steps empty for jobs 139101647852, 139133590679, 139137214589, 139133590246, 139137248058; all five log calls returned 404 BlobNotFound. CI failure cause unknown. No CI rerun triggered. Local git ls-remote again returned 128, DNS could not resolve github.com. Connected cloud box listed hibernated; not awakened, no billing change or host access claimed.
- Zero verified canonical closures; 0/10 fully verified readiness gates. Candidate #830/#831/#833 remain separate, unmerged; no application or production changes.

### Finite remaining evidence packages (not new independent defect counts)

| Package | Workstream | Required evidence |
|---|---|---|
| E1 Exact candidate integration | W0 | Authorized complete checkout, exact combined SHA and backend/frontend regression, genuine CI logs or local artifacts |
| E2 Order lifecycle | W1 | Isolated paper/test identities, signal-to-fill-to-exit, partial fills, recovery and broker reconciliation |
| E3 Risk and funding | W2 | Shared account capital and margin, simultaneous reservations, daily limits, scoped protection and safe refusal |
| E4 Historical replay | W3 | Authentic provider/contract/calendar history, as-of lot sizes and charges, causal reproducible P&L |
| E5 Operator workflow | W4 | Create/edit/save/activate/readback, actual runtime mode/refusal and genuine Arc To-do reconciliation |
| E6 Independent economics | W5 | Frozen walk-forward, holdout and forward evidence, fee/slippage and regime stress; no tuning on holdout |

E1–E6 remain unverified. The inaccessible execution and evidence dependencies, not a finite count of undiscovered bugs, prevent audit closure. The audit-only boundary is unchanged. No new speculative CV IDs added in this checkpoint. Do not treat repeat continuation alone as implementation authorization.

### E1 integration runner handoff

25 November 2026. Cloud workspace list_dir(main,/workspace) failed with explicit empty machine-time credit wallet error; no wallet top-up or access achieved. This is distinct from unknown CI failure cause. Rechecked exact #830/#831/#833 heads and changed paths (3/11/16), same baseline b535eca9bbcfc840f6f421404b0b447d9b925552. Local conversation artifact sterling_arc_integration.zip contains verify_arc.sh (SHA256 1740ffbfedd4b1ea19c97cbd785649820fa28f96f1e86266c866f273c40e808f), README, synthetic self-test and actual checkout attempt log. Helper fetches pinned candidates into new disposable Git repository, checks ancestry, disjoint paths, exact path blob/mode, creates detached local synthetic audit commit (not a production merge), then optionally builds dependency-only Docker images and runs focused/full backend, frontend typecheck/full Vitest with network none, read-only checkout and isolated evidence mount; no production directories, database, broker credentials or Docker socket mounted. Docker dependencies/build stages are NOT tested here. Bash syntax and synthetic three-branch integration passed; first overlap rejection test exposed conditional errexit weakness, corrected explicitly and rerun: overlap refused and checkout left clean at base. Actual prepare failed GitHub DNS, exit 128. Docker CLI not available in this sandbox. Archive integrity passed. No new application test counts, no E1 verified closure, no production modification. E2–E6 remain pending. User can run the helper on a separately authorized Linux/Docker environment with disk space and network for dependency installation; inspect raw logs before any sharing. No remote code or test rerun triggered.

## Superseding checkpoint — CV-60 and remediation handoff

25 November 2026. Latest immutable evidence head before this checkpoint e3fcd30125ece07820f8062239b781f0962821e2. No executable repository changes.

- Canonical inventory unchanged: 61 records (23 P0,26 P1,8 P2,4 P3), 78 historical aliases and 45 source-oriented assessments. Supplemental CV-01–60 are cross-referenced investigations, not 60 additional independent defects. Cumulative reported comparisons 364 (205 pass,159 fail/mismatch); not integrated regression.
- New portable chat artifact sterling_arc_evidence_cv60.zip, 80,503 bytes, 71 archive entries, SHA256 802cbe70a8614dbac1bc3c04fc14e1009ec7b454c4145d5ba9cfd8b086764515. Executed all 17 available counted harnesses: 275 comparisons (155 pass,120 fail/mismatch), all counts matched recorded outcomes. Extracted to a fresh temporary directory and reran successfully. Initial aggregate runner failed to parse lowercase pass/fail summary for last harness; corrected case-insensitive parser, updated manifest and reran. Original fixture code and logs preserved; absolute dependency source paths relocated only in temporary copies. Python 3.13.5, NumPy 2.3.5, pandas 2.2.3, Pydantic 2.13.5. Earliest 89 reported comparisons (50 pass,39 fail/mismatch) not available in this bundle and not rerun. Diagnostics are bundled but not double-counted. Reproduced aggregate counts are not independent reviewer approval or production validation.
- Remaining six evidence packages E1–E6 unchanged. No new speculative CV IDs or counted comparisons added by this checkpoint.

### Remediation crosswalk for CV-49–60 (prior findings consolidated)

| Evidence | Canonical families | Evidence package(s) | Minimum acceptance and dependency |
|---|---|---|---|
| [CV-49/50](arc-regression-funding-contract-followup.md) | 005/022/056 | E1/E3/E4 | Fund deterministic positive execution fixtures; assert trades occur; retain separate insufficient-funding negative cases. Preserve admission rule. |
| [CV-51](arc-provider-window-validation-followup.md) | 001/005/019/020 | E4/E1 | Verify actual requested vs returned instrument/window/interval/session and candle closure; define special sessions, warmup and coverage contract. |
| [CV-52–54](arc-request-configuration-followup.md) | 002/007/013/024/033/053/056/059 | E3/E4/E5 | Reject nonfinite financial values, invalid explicit distances and unsupported contract/expiry by strategy; expose effective config. Separate omitted/default parameters from invalid inputs. |
| [CV-55/56](arc-adaptive-parameter-cutoff-followup.md) | 007/015/019/020/024/059 | E4/E5 | Typed per-version parameters; explicit filter semantics; approve absolute or relative session entry restriction before changing cutoff behavior. |
| [CV-57/58](arc-capital-reconciliation-followup.md) | 017/018/022/023/056 | E2/E3/E4 | Closed replay cash conservation and terminal mark checks; per-leg time, qty, price basis, fee, reason, remaining inventory and realized P&L ledger. CV-58 source-only. |
| [CV-59/60](arc-live-risk-evidence-followup.md) | 002/012/033/041/050/056 | E2/E3 | Strict signed integer inventory and positive integer lot evidence; absent/malformed/contradictory distinction; actual writer/adapter validation and integrated safe refusal. Preserve lawful reduction. Conditional P0 pending reachability proof. |

Numbers in canonical-family column are ARC-RCA IDs; crosswalk consolidates existing subcase mappings rather than asserting new canonical closures. Canonical priority remains unchanged; proposed subcase priority and approved operating policy are distinct.

### Closure conditions and blocker

0/61 canonical records have verified closure; 0/10 readiness gates fully verified. Latest runtime-access findings remain prior checkout DNS failure, inaccessible CI logs (cause unknown) and empty cloud machine-time credit wallet, not retested this checkpoint. Complete candidate integration, authenticated isolated lifecycle/risk evidence, actual historical data, actual operator workflows and Arc To-do readback, and frozen independent economic evidence remain unavailable/unverified. Do not interpret more isolated tests as readiness, or generic continuation as authorization for code fixes, deployment, risk changes or trading. A useful next action is obtaining exact integrated test evidence, using the previously supplied E1 integration runner on an authorized isolated environment, or supplying an exact repository/test-evidence bundle. No new remote code, CI rerun, production access or broker action.
