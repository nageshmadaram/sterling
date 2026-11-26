# Arc engineering continuation — 26 November 2026 IST

**Latest checkpoint:** source `933dc59be686e7873b78e3a5ecfdb8f32d0920ee`; all 868 backend files **15,011 passed / 30 skipped**, frontend **4,098 passed**, build/typecheck passed, Chromium **18** and WebKit **18** passed. Exact-source backend and frontend container builds/runtime smoke passed. The existing installation is now running from the encrypted 256 GB card, with the original machine installation retained. Arc candidate remains draft, unmerged and undeployed. CI/CD and independent review were waived by the user; no live/economic authority was granted.

Draft PR: https://github.com/nageshmadaram/sterling/pull/861
Recovered head: `7bee1ef5b60ac57606e51ea3e7009a1e6dc84ceb`.
Main: `b535eca9bbcfc840f6f421404b0b447d9b925552`.
No production deployment, live broker operation or release certification.

## Recovery and reconciliation

Read the canonical master issue register, closure register and consolidation evidence before editing. No superseding PR was found. Branch `integration/arc-candidates-20261125` at `28bf3d449c0afdfa04a7892a3289c648e283337f` diverges (6 integration-only, 148 selected-candidate-only commits by ancestry). The candidate branch at `145f1833cea9920457643605516a120706308305` was also recovered. Ancestry alone does not establish lost functionality. Compared source/function inventories and exercised retained sibling tests; do not blanket-close all fourteen historical divergent paths.

GitHub check annotation for job 139478849192 explicitly says account payments failed or spending limit must increase. Jobs have no execution steps. This explains unavailable CI, not a test pass. Local fresh locked environment installation failed for disk space; recovered existing CPython 3.12.13 runtime instead (all 73 locked package versions match, normalizing extras names). Initial diagnostics also used CPython 3.14.4 with different package versions. Keep these results distinct.

## Implemented repairs

- Preserve `expected_raw` through the expiry runtime configuration wrapper. Real configuration writes now reach the conditional writer; a stale update still returns 409. New regression covers success, conflict and readback.
- A terminal protective trigger can release its local ownership only after confirmed cancellation or strict proof that it is triggered and every reported child has completed at the exact quantity already attributed in `exit_fills`. Reject missing/contradictory identity, partial or unknown children, unreadable history, changed position/account/session and lost ownership. This fixes the reproduced stop-out/re-entry refusal without treating broker absence or flat inventory as cancellation.
- Virtual Gamma uses its owner-bound real market-data source for fresh quote reads. Virtual orders remain virtual. Wrong-owner source refuses; live-shaped and virtual reconciliation fixtures exercise both paths.
- Gamma settings show the server's effective fixed strike count and use trader-readable warning text. EMA instrument search tests freeze the date and explicitly test before/on/after expiry.
- Reconcile stale fixtures with durable submission callbacks, strict margin/MTM shapes, registry revisions, historical lot assumptions, and shared protection delegation. Do not restore permissive production behavior to satisfy an obsolete fixture.

## Verification checkpoint before source commit

These are development results with synthetic broker fixtures and disposable databases, not economic evidence or independent acceptance. Overlapping suites must not be summed.

| Check | Executed result |
|---|---|
| Initial focused replay/settlement/reservation modules, Python 3.14 | 232 passed |
| Initial 59 changed backend modules, Python 3.14 and locked Python 3.12 | Each 1954 passed, 12 failed; reproduced same stale integration cases |
| Scoped corrected backend run, locked Python 3.12, before final trigger/Gamma edits | 2018 passed |
| Configuration wrapper/arming suite | 38 passed |
| EMA/Gamma API suite | 67 passed |
| Terminal ownership/Gamma including wrong-owner refusal, locked Python 3.12 | 62 passed |
| Lifecycle, SuperTrend stop-out, Gamma and simulation suite, locked Python 3.12 | 72 passed |
| Four changed frontend test modules | 46 passed |
| Frontend production build/typecheck | Passed |
| Full frontend diagnostic at recovered source | 4061 passed, 34 failed across 15 files; two Gamma failures subsequently repaired, full rerun pending |
| Full backend diagnostic | In progress; started before the final repairs, cannot certify the resulting source |

Unchanged-from-main frontend test files still have diagnostic failures in profile/auth/navigation/media/CSP/style-budget areas. This comparison is not a baseline execution and does not prove their cause. Full regression remains a release blocker.

## Acceptance and next evidence

No independent reviewer receipts or current authentic economic datasets were supplied or established. Reconciled formal acceptance remains **0/61**, economic acceptance **0/4**. Candidate mapping is not acceptance. Update exact source SHA, run logs, hashes and remaining failures after verification completes. No gate waivers, production migrations or trading activation.


## Completed source-89c8670e diagnostic and next integration batch

All **868** discovered backend test files were assigned exactly once to four isolated processes, using the matching locked Python 3.12 runtime. Results: **14,900 passed / 107 failed / 30 skipped**. This is a file-partitioned execution, not a green CI result or a single-process full-suite pass. Complete compressed logs, file assignment, installed-version comparison, CI annotations and raw-log hashes are retained in `arc-verification-89c8670e/`.

The exact-source frontend rerun completed **4,064 passed / 32 failed** in 445 files. All 32 failed nodeids reproduced on frozen main `b535eca9` (32 failed / 141 passed in the 14 failing modules); no candidate-only failures in that set. See `arc-frontend-baseline-comparison.json`. Do not silently waive this red baseline gate. Data-lake suite: **298 passed**. Secret scan completed without findings.

The backend failures were grouped by their actual traceback. A shared Snapback broker fixture omitted explicit MTM fields, which now correctly refuses admission. Older persistence tests mocked legacy config getters instead of the revisioned store or manually inserted cache rows without a baseline revision. Other fixtures omitted fresh margins, exact cumulative quantities, attributed child identity or an explicitly known MTM flag. Complete the fixture evidence at its real boundary; never relax production admission, restore inferred fills, or silently treat missing evidence as zero. Derivative fixtures now use explicitly synthetic future contracts; Gamma's frozen-time test supplies complete metadata and a consistent quote clock. One Telegram assertion was stale against current product naming and was reproduced on main.

Failed trailing-stop alerts now retain the previous stop alongside the desired, unconfirmed stop. The uncertainty fence and failure severity remain in place.

The selected failing-nodeid rerun progressed **62 passed / 45 failed**, then **99 passed / 8 failed**, then **105 passed / 2 failed**, finally **107 passed**. The final two failures exposed test isolation: a corruption fixture left a durable bad registry available to later tests, and quote-time defaults depended on import order. The corruption tests now have isolated cache cleanup and quote evidence is explicit. These reruns overlap: they are not additional unique test totals. Full affected-module and resulting-source verification remains pending for this batch.


## Provider contract cross-check

The [official Kite GTT API documentation](https://kite.trade/docs/connect/v3/gtt/) distinguishes a triggered parent from the resulting exchange order and describes the dormant other leg of a two-leg OCO. The recovery repair therefore does not treat the parent status alone as execution proof: it requires exact child identity, complete quantities, prior attribution and current ownership before releasing the local fence. This documentation check is not a live broker acceptance receipt.


## Final verified development checkpoint

Preserved the newer remote commit `473162cc` (exact iOS bootstrap CSP hash) by fast-forward; no remote work was overwritten. It changes only `frontend/nginx.conf` relative to `84c84017`. The backend tree is byte-identical to the last tested backend fixture commit.

| Disjoint backend group | Source commit | Result |
|---|---|---|
| 0, 217 files | `84c84017a72b9a69a787d51f34aeed1848be56f7` | 3,285 passed, 2 skipped |
| 1, 217 files | `b7eeed2c6476ee417a52da29d15d12a2251afaca` | 5,139 passed, 17 skipped |
| 2, 217 files | `b7eeed2c6476ee417a52da29d15d12a2251afaca` | 3,447 passed, 8 skipped |
| 3, 217 files | `b7eeed2c6476ee417a52da29d15d12a2251afaca` | 3,136 passed, 3 skipped |

Total: **868 files, 15,007 passed, 30 skipped**, with zero failures in the selected final runs. Only group 0 was repeated after its cache-only recovery fixture was corrected to use `positions.register`. The other three groups' files and all application code were unchanged. This is explicitly a partitioned local regression campaign across these source checkpoints, not a claimed single-process exact-PR-head CI pass. The final recovery module itself passed all 50 cases.

At preserved source `473162cc`, full frontend execution: **4,065 passed, 31 failed**, in 445 files. The remaining 31 failure nodeids are a subset of the 32 reproduced on main `b535eca9`; no new candidate-only failure. The remote CSP correction resolves the remaining baseline CSP failure. Current-source frontend build/typecheck passed. Gateway static containment: **6 passed**. Frontend-only release compatibility: **100 passed**. Data-lake suite: **298 passed** in the earlier unchanged component run. Credential scan returned exit 0. Backend compile and work-record structure checks passed. These overlapping/independent component results are reported separately, not added to a unique-test total.

Artifacts: `arc-verification-final/` includes exact group/source identities, complete compressed logs, summaries, CI annotations and SHA-256 hashes. Earlier red runs remain in the two prior evidence folders; they were not relabelled as passes.

### Remaining gates and external blockers

- Frontend baseline remains red with 31 reproduced failures. Its expected UI contracts require reconciliation before a repository release; this task does not waive that gate.
- Current-source GitHub Python 3.12, frontend typecheck and Vitest jobs have no steps; annotations explicitly report account payment/spending-limit failure. Python 3.13 was cancelled by the matrix after the other job failed. No remote pass is asserted.
- Docker daemon is available, but its volume had only about 1.4 GB free at the latest check. Container build/smoke was not run; no user images, caches or runtime data were deleted to create space. Real-browser/device and authenticated target-host/broker acceptance are not established.
- No qualifying independent review was returned for PR #861. No new authentic frozen native/forward economic dataset or reviewed receipt was recovered. Formal closure remains **0/61**, economic acceptance **0/4**. Full tenant/account attribution, actual incident lineage and economic conclusions cannot be inferred from synthetic fixtures.
- Live KITE tracking is unavailable in this isolated checkout; the committed pending work record is the durable fallback, not a saved live To-do ID. It remains pending for reconciliation.

No merge, production deployment, broker transaction, live-control change, gate waiver or economic promotion was performed. Continue acceptance only with the actual required evidence; do not convert this engineering checkpoint into VERIFIED receipts.

## 26 November development deployment continuation

The user authorized development deployment and explicitly waived CI/CD and independent review. These waivers do not alter execution, rollback, storage, identity or live-trading controls. The prior external-review-only language in the closure table is superseded by this policy update; no receipt was manufactured.

The 31 remaining frontend failures were resolved. Tests now follow the current account overview destinations, accessible login/workspace/information/logout labels, delayed drawer dismissal and real pointer-event coordinates. Avatar checks still require backend confirmation before persistence. TV/Radio standalone exports and the generated media class inventory were regenerated. The design-literal budget was restored without raising limits: fixed shared tokens preserve the exact legacy colour and dimension values, including under semantic preset overrides. Reverse token expansion proves both changed stylesheets equivalent to their prior values, ignoring whitespace/hex case.

Full final frontend: **4,096 passed in 445 files**, exit 0. Production build/typecheck passed. **18 Chromium browser cases passed** (15 mobile geometry cases plus three application navigation cases), using built assets and synthetic API fixtures. Backend source is unchanged by this continuation: retain the earlier **15,007 passing / 30 skipped** grouped campaign with its documented source boundaries. This is not an exact-head CI or live broker test. Credential scan and work-record validation passed. Complete diagnostic failures and final logs/hashes are preserved in `arc-deployment-readiness/`.

The live KITE tracker was recovered on the actual host: **f4b6a29494f7**, saved and read back. The old pending record is reconciled and retains its history.

### Observed deployment refusal

- Existing backend is healthy at `da35478086d324173b2033c01e79681c234f8845`. Candidate frontend-only compatibility returns `SOURCE_OR_CONTRACT_CHANGED_backend`; a coordinated backend rollout is required. The existing public health route answers ready but provides no SHA, and the attempted public build-identity route returned 404; no current candidate public identity is asserted.
- Actual publication preflight exited **2**: less than **2 GiB** free (about **1.3 GiB** observed). No user cache, backup or runtime data was deleted and the storage guard was preserved.
- The actual durable **25 November rollback backup**, stamped with the running backend identity, failed restore verification: checksum mismatches in `prospective_main.db`, `snapback_observations.db` and its checksum sidecar. The supported restore check recorded FAILED; no checksum was rewritten to manufacture success. The live database was not restored or replaced.
- Local exposure reads **0 open positions / 0 unresolved intents**. Broker inventory remains **UNKNOWN** because the existing Kite session has no usable access token. Unknown is not flat. No broker order was placed, changed or cancelled, and no credentials were entered. Existing SAFE_MODE and initialized global HALTED remain engaged.

Development deployment therefore **did not occur**. Recovery needs durable storage capacity, a fresh matching backup with a successful isolated restore, and an operator-reconnected broker session so coordinated-maintenance checks can establish account state. Container smoke and physical-device acceptance remain unverified. Authentic current frozen native/forward economic evidence and exact-source formal receipts remain absent: **0/4 economic and 0/61 formal receipts**, with independent review now waived. Local regression passes do not replace authentic market outcomes or host receipts. PR #861 remains an isolated draft candidate; it was not merged merely to trigger publication.

## Follow-up: remaining software contracts and card storage

The user requested completion of remaining checks and copying Sterling to the 256 GB card, keeping the current installation in place as a backup. A new encrypted Linux volume was created in a dedicated file on the existing exFAT card; no existing card files or partition were erased. The application copy is in progress. The storage helper only unlocks/mounts and verifies an already provisioned volume: exact outer/image/encryption/filesystem identity, private configuration/key, Linux mount, write access and storage reserve; it has no format or fallback path. Eight security checks and actual card permissions, links, fsync/rename, concurrent SQLite WAL commits, killed-writer rollback and encrypted remount checks passed. The empty temporary Sterling-Probe was removed at the user's request.

A remaining canonical 018/CV-08 gap was reproduced: unified replay still called an unfinished position a completed terminal liquidation, and holdout diagnostics scored it. The result now reports explicit `open_positions`, remaining and partial quantities, modelled realized/unrealized contribution and estimated liquidation costs. Equity and drawdown retain the mark; completed counts, win rates and Monte Carlo exclude it. Economic diagnostics refuse either current open positions or legacy END_OF_DATA trade rows. No real fills or cash settlement are inferred. A rapid-click race in the backtest action was also reproduced and fixed with synchronous in-flight ownership through settlement. The WebKit header fixture now loads its local stylesheet imports instead of failing on unresolved about:blank URLs; all layout assertions remain.

Exact tested worktree: **15,011 backend passed / 30 skipped**, all **868 files** in four disjoint groups, and **4,098 frontend passed in 445 files**. Build/typecheck passed; final **18 Chromium and 18 WebKit** cases passed with built assets and fixture APIs. Tests, before/after failures, full logs, source hashes and scope are in `arc-followup-verification/`. This is local verification with CI/CD and independent review waived, not a claimed CI or real-money acceptance.

The former external host blockers were actually repaired: three historical disposable restore-test copies were archived after every file checksum was verified, preserving the durable original backups; root reserve recovered. The user reconnected Kite and the read-only exposure check returned local/broker zero. A fresh backup matching running backend `da35478086d324173b2033c01e79681c234f8845` restored **3,184,885 rows across two databases**. The supported maintenance gate returned allowed=true with no blockers, existing SAFE_MODE and initialized global HALTED, and no authority for new entries. The old failed backup remains failed historical evidence. Card service cutover and updated-source deployment are not yet claimed.

## Verified card cutover and exact-source container checks

Sterling now operates from `/run/media/nageshmadaram/STERLING-CARD/Sterling`, with Python and its 73 pinned dependencies under the same encrypted card volume's `Runtime/`. `/home/nageshmadaram/Sterling` remains in place as the original backup, including its local TV template modification. Existing card files were preserved. The empty temporary Sterling-Probe was removed. This is a same-version storage migration: backend `da35478086d324173b2033c01e79681c234f8845`, public frontend `c8c30e39cdf85073c0dc7a14f2ff610e9bec1111`. The later instruction to finish work **except deployment** is respected: no Arc source merge/promotion is claimed.

All four application services were quiesced before the final sync. Both current database copies matched the stopped originals by SHA-256 and passed full SQLite integrity checks. All 5,428 tracked working files initially matched, preserving the dirty template. Only card operational paths and symlinks were rebased; environment=production, existing settings, credentials, SAFE_MODE and initialized HALTED were preserved. Card runtime/executable, service working directories, actual DB path, local/public readiness and authenticated PCR Desk reload were verified. A separately launched old terminal presentation manager was identified by its exact process/CWD and stopped gracefully, allowing the card gateway to own its port. Original source was not upgraded or removed.

The protected bootstrap and volume key remain on the machine; application/state/log writes and future configured rollback backups use the card. Each service orders startup after a separate mount/identity prerequisite, then verifies the card again. A real isolated systemd negative test with the wrong encryption UUID refused before its application command ran. Earlier real encrypted lock/unlock/remount and concurrent/killed SQLite-writer checks also passed. No hot removal or machine reboot was attempted; boot-time UDisks authorization before a user session is not claimed. Controlled rollback service/terminal configurations are retained privately under `~/.config/sterling/storage-migration-20261126/`. There is no automatic fallback to the machine backup or a new empty database. Keep the card connected while Sterling runs.

Both actual Dockerfiles built exact commit `933dc59b` using an isolated rootless BuildKit worker; the user's Docker daemon was unchanged. Backend startup ran under production authentication with disposable strong secrets/admin, no real credentials, LIVE_EXECUTION=0 and a network namespace containing only loopback. Health proved exact artifact SHA, anonymous account access returned 401, and graceful application shutdown completed. The frontend's unmodified nginx configuration passed syntax validation and served actual built index/identity bytes over loopback in another isolated namespace. Its Docker context lacks Git/backend source, so its generated changelog is build-only and backend source fingerprint is blank: this does **not** satisfy frontend-only host compatibility or release-history acceptance. Initial local filesystem export stalled and a first extraction hit temporary quota; incomplete copies were discarded, the complete tar export was extracted on the card, and only that complete artifact was used for passing runtime checks. Disposable image files and the isolated builder were removed/stopped after proof capture.

`arc-card-cutover/source-criterion-receipts.json` binds seven local software criteria (003, 014, 021, 022, 048, 054, 057) to the immutable source bytes and actual passing nodeids/artifact hashes. Seven additional CAGR boundary probes passed. These receipts advance source acceptance but deliberately do not manufacture full dossier closure, exact-candidate target-host/operator evidence, physical-device results, incident lineage, real broker lifecycle or economic outcomes. Full formal closure remains **0/61**, freshly reconciled, with seven source criteria explicitly evidenced. No runtime AcceptanceRegister VERIFIED record was imported.

Actual post-migration read-only inventory contains 2,999,388 OHLCV rows but zero option-IV, calibration, ATM, simulation or trade-journal trades in the inspected ledgers; OHLCV schema lacks provider identity. The four economic assessments are explicitly **INCONCLUSIVE / 0 accepted of 4**, with no confidence interval or cost-stress return invented. The 60 complete sessions / 300 authoritative completed trades and other per-lane promotion conditions are unchanged. Native premium/contract provenance, genuine forward outcomes, exact-candidate host acceptance and physical-device proof remain the concrete outstanding evidence, rather than the now-resolved old storage, broker-session and rollback blockers.

See `arc-card-cutover/` for sanitized copies, source-bound receipts and SHA-256 manifest. The live To-do is `f4b6a29494f7`; PR remains [#861](https://github.com/nageshmadaram/sterling/pull/861).

### Fresh card rollback proof

The active card installation created its new configured rollback backup on the card at `Backups/2026-11-26T092221.924313Z`, matching installed backend `da354780`. The supported restore check **PASSED 3,268,795 rows across two databases**. Secret-bearing state/file manifests stay private; sanitized result and full restore-check output are committed. This supersedes the earlier in-progress card-backup status. Historical machine backups remain untouched.

The final supported maintenance check was re-run **from the card installation against its fresh card backup**: allowed=true, no blockers, matching running/backup SHA, restore passed, broker/local positions and intents zero, SAFE_MODE active, operator HALTED, authorizes_new_entries=false. This read-only gate check did not deploy or restart Arc.

## Familiar card startup command

The user requested keeping the simple `./sterling.sh up` workflow. The card's
launcher now routes plain `up` to the existing matching backend/web services.
It does not restart active services or spawn a competing presentation manager.
Wrong-checkout, partial service configuration, failed service start and extra
managed options refuse; a configured local unit with an unavailable user bus
cannot silently bypass services. Standalone installations retain their old
launcher and status routing remains unchanged.

Before the repair, the new behavioral fixtures reproduced six failures/two
passes. Afterward all eight launcher cases and eight unchanged storage-security
cases passed (16 total); shell syntax passed. The exact reviewed wrapper was
installed atomically on the card and `./sterling.sh up` executed successfully.
Backend/web PIDs and start timestamps were identical before/after and backend
health stayed alive at the retained installed SHA `da354780`. The original
machine launcher checksum remained unchanged. This is a launcher-only update,
not the deferred Arc application deployment or trading activation. Actual logs,
source hash and host proof are in `simple-card-up/`.

## Remaining implementation — observation-time and provenance repair

At parent0d75f954, thirteen new canonical004/006/015/018/020/023 probes
reproduced12fail/1pass. The generic replay consumed cutoff-candle extrema after
its allowed boundary, used missing/next-session observations as if they supplied
a required cutoff, timestamped close-dependent marks/equity before observation,
accepted unsupported positional/timeframe settings and assigned the requested
provider name to unattested directly supplied candles. These are new reproduced
software gaps, not an assertion that all remaining work was paperwork.

The replay now exits a boundary-aligned bar at its eligible close; a deadline
inside a coarse candle uses the earlier observed open, with opening-gap standing
protection still first. A missing required cutoff observation refuses; a stop
that already closed before a gap remains valid. Opening, closing and assumed
intrabar exit windows are explicit. Marks and equity use closing observations,
including provider-validated shortened session bars. Unsupported generic
positional/unknown frames refuse before history access; the UI disables the
unsupported daily option, qualifies research risk instead of saying Live, and
exports assumed exit bounds. Direct engine input defaults to UNVERIFIED_INPUT
rather than claiming the requested provider. TrueData label semantics remain
unestablished; no validated closing-time metadata is fabricated for it.

Run/comparison/walk-forward return typed503 on missing execution observations.
Failed walk-forward exposure remains durable in the temporary SQLite registry;
its returned owner-bound experiment ID permits readback while another owner
gets404. This is disposable fault-injection proof, not a broker incident receipt.
Focused results:203backend passed,10frontend passed,production build/typecheck
passed. Current full regression is pending. Actual repro/final logs and source
hashes are in `arc-observation-repair/`. Existing card services, original backup,
installed launcher and live controls were not modified by this candidate batch.


## Independent observation-window verification — 26 November 2026

Recovered remote head `1ae03bf5d251bfd3b3a2127182a8b51779496e17` and read the canonical master, closure, dossier and consolidation records. Another run was actively using the existing local test checkout, so this run used a separate local clone without changing that checkout. The cloud workspace is hibernated and billing reports no included box; it was not woken and no paid infrastructure was provisioned.

New executable probes reproduced overlapping observation windows: the previous code accepted both interval-derived closes and explicitly supplied closes extending beyond the next candle's open. This permits observation windows to overlap even though individual labels are valid. The generic research replay now refuses with `ReplayObservationUnavailable`; the existing API mapping returns the typed unavailable-data response. Adjacent windows, valid shortened closes and gapped windows remain supported. No production risk, safety or trading setting changed.

Actual execution in this run: before repair **18 passed / 2 failed**; after repair **123 passed** in five modules; final nine-module replay regression **253 passed**, zero failures. Counts overlap. Python **3.14.4**, pytest **9.0.2**, existing local user packages; this is explicitly diagnostic verification, separate from the historical locked Python 3.12 campaign. Network access was absent inside the test namespace; process environment, home and test state were isolated. One existing pandas date-parsing warning was retained. Logs, passing nodeids, environment and source/log hashes are in `arc-overlap-verification/`. No full current-source backend/frontend, CI, container, broker or target-host pass is asserted.

Formal closure remains **0/61** and economic acceptance **0/4**. Authentic market data and host/device/incident evidence remain outstanding. No merge, deployment, production storage, broker access or gate bypass occurred. Live To-do updates require prohibited production storage access, so this continuation uses the complete durable record `pending:arc-isolated-observation-verification-20261126`; existing live item `f4b6a29494f7` was not accessed or claimed updated.
