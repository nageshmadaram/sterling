# Phase 1 handover implementation and acceptance evidence — 8 November 2026

PR #567, branch `feature/options-intelligence-cleanroom-20261108`.
Initial immutable head `7f19cca35122f4b14f342de73438fa734df54827`.
PR base initially reported `5c609eb1a99398b7a70246f80c7937c2330eefc3`.

Concurrent remote Phase 1 update `d4d1adf0db008abc86e04d6dcc983ee17f0ffab8`
contains another contributor's compile repair and main
`b28c68b8786eba1ccf8f621ffbaa920df4e89459`. The first push correctly rejected a
non-fast-forward. This merge preserves that contribution and our account/exchange
fixes. Four overlapping test/tracking conflicts were resolved with account-aware
tests, equivalent act/registry fixes and both tracking histories. Earlier passes
remain scoped to their tested parents; fresh combined-head checks are mandatory.


## Implemented corrections

- Reproduced nonreactive exchange reads, disabled-query manual refetch and
  re-enabling BFO when explicitly saving NSE+NFO. Added a subscribed exchange
  reader for same-tab and cross-tab changes; explicit saved selections now win.
- Reject disabled exchange cache rows and suppress its chain/legacy research
  fallback. Guard manual refresh and reset quote/pin/flow state on exchange or
  account changes. Account changes remount manual load and selected-contract state.
- Added bounded authenticated GET `/research-quotes` (1–25 distinct NFO/BFO
  symbols). All new research reads supply expected account identity; server
  checks it before client acquisition and keeps that selected client across an
  in-flight switch/renewal. Frontend refuses mismatched or absent attestation.
  Older research backends fail closed rather than silently satisfying this UI.
- Classic `/quote`, native option-chain hook, original six-key chain response,
  nine-icon rail and default Extended OFF remain covered by regressions.
- Ignore undocumented native quote IV, reject invalid research spot/strike/venue,
  and preserve null Greeks when IV is unavailable. Expiry-day research uses an
  explicit 15:30 IST cutoff rather than accidentally dropping today's contracts
  at midnight; independent venue-calendar acceptance is still required.
- Fixed the existing unclosed JSX expression and settings-registry compile
  failure. Replaced added raw research font/radius values with existing design
  tokens rather than raising the regression budget.
- Repaired stale tests: React store changes need `act`; Classic hides Extended
  navigation; media Explore mounts on entry, palette values come from current
  Stellar tokens, and section navigation intentionally precedes the watch scene.
  No media production code was changed to satisfy old expectations.

## Executed validation before final-head rerun

| Gate | Result / scope |
|---|---|
| Full TypeScript + production build | PASS (`npm run build`) with lockfile dependencies |
| Full frontend | PASS: 380 files / 3291 tests; one subsequently added cached-chain-disable regression passes separately; exact-head full rerun follows commit |
| Research backend + account routing/safety | PASS: 212 tests; latest source-spot/account attestation subset 30 tests PASS |
| Disposable restore / coverage | PASS: 101 tests; not production restore approval |
| Research mounted browser | PASS: 10 cases, 320/375/768/960/1440 × light/dark, GET-only fixtures and no page overflow |
| Media real-template browser | Initial 103/107 PASS. Four obsolete test cases corrected and 4/4 PASS on rerun; do not present the initial run as 107/107 |
| Dependency audit | `npm audit --json`: 0 reported vulnerabilities at time of execution; not a full license/security audit |
| Secret scan | `bash scripts/snapback_secret_scan.sh` completed successfully |
| Independent security / real NFO+BFO / production restore | UNVERIFIED; blocks release |

Commands: frontend `npm run test -- --run --maxWorkers=4`;
`npx playwright test -c playwright.research.config.ts`; `npm run e2e:media`;
`npx playwright test -c playwright.media.config.ts -g 'categories preserve shared touch|follows the TV watch layout'`.
Backend `python -m pytest` targets `test_research_account_binding.py`,
`test_kite_option_chain_research_exchange.py`, `test_kite_research_futures_universe.py`,
`test_kite_router.py`, `test_kite_accounts.py`, `test_kite_ticker_account_binding.py`,
`test_account_policy.py`, `test_greeks_budget.py`, `unit/test_shadow_origination.py`,
`services/test_kite_engine_account_routing.py`. Recovery targets:
`unit/test_backup_manifest_restore_proof.py`, `unit/test_release_backup_gate.py`,
`unit/test_backup_coverage.py`, `unit/test_full_backup_contents.py`.

## Numbered user verification (isolated candidate, not deployed)

1. Open authenticated KITE Settings, leave Extended OFF: original navigation and
   native option-chain controls remain; no new research request is made.
2. Enable Extended, choose Enhanced F&O, load both masters. Disable BFO while
   research remains mounted: SENSEX rows disappear; Refresh requests NFO only.
   Disable NFO too: no futures cache rows or requests. NSE+NFO stays saved after reload.
3. Select Enhanced SENSEX OI, then disable BFO: cached PCR/OI disappears and refresh
   is disabled. Invalid/missing source time, account or venue must not show metrics.
4. Switch accounts with a slow read active: prior selection, quote samples, pins
   and flow comparisons disappear; stale A results never become B research.
5. At each requested viewport/theme inspect research; run Echo/Space using
   controlled media fixtures. Actual authenticated broker and public-stream QA
   remain separate acceptance steps.

## Release decision and independent acceptance

**NO-GO. Draft, unmerged, undeployed. No release acceptance or live execution authority.**

Todo ID: 419f106ec867. Saved and read back in the live KITE tracker. Original
pending records retain their historical findings; current local results supersede
only their unavailable-local-testing statements. Implementation and self-review
are not independent security, financial or market-data approval.

Both supplied handovers were recovered from the referenced chat attachments.
Their full scope is not complete: data-dependent Greeks/IV methodology, historical
OI alignment, replay/backtesting, basis/roll, journals/alerts and full application
acceptance remain open. No restricted reference-app source/assets were imported.

### Blocker register

| ID | Severity / surface | Evidence, remaining requirement and smallest safe next step |
|---|---|---|
| REL-01 | Critical / independent acceptance | No authorized independent security/risk/financial review against this head. Assign separate reviewers and record identity, exact SHA and findings; no self-approval. |
| DATA-01 | High / NFO+BFO | Tests use explicit offline fixtures, not authenticated live broker receipts. Validate master enumeration, actual quote schema, session/account switches and contract/source timestamps separately for both venues with an existing authorized session. No credentials were entered or revealed. |
| DATA-02 | High / IV and rights | Native Kite full quote does not establish observed IV. Phase 1 now refuses the undocumented extra IV field. An independently tested estimator and independently reviewed broker/exchange rights are still needed for nonempty live volatility analytics. |
| OPS-01 | Critical / runtime compatibility | Read-only runtime probe returned backend `5c609eb1a99398b7a70246f80c7937c2330eefc3`; drafts require additional research endpoints. Frontend-only promotion is insufficient. Manager also reported `BACKEND_OWNERSHIP_UNVERIFIED`. Establish backend ownership, compatibility and approved rollback before release. |
| OPS-02 | High / production recovery | Disposable SQLite restore-mechanics/coverage tests do not certify an actual production backup. Demonstrate isolated restoration of the intended release's complete backup, including row counts and secret-safe coverage, before promotion. |
| CI-01 | High / infrastructure | GitHub check `128558704184`, run `42424151454`, reports jobs not started because recent payments failed or spending limit needs increase. Runner 0 / no steps is infrastructure failure, not test success. Travis build `279146299` was queued. Account billing owner must restore runners or independently accept local evidence under repository policy. No checks disabled. |
| MAIN-01 | High / target integration | Initial main `dbe3c60aa53e1211681ff74db7daba9c91bd9f38` advanced during work through `b28c68b8786eba1ccf8f621ffbaa920df4e89459`. Phase 1 now includes that pinned main via remote d4d1adf0; combined-head tests are mandatory. Phase 2 remains independent on its original base until shared contracts are accepted. No force push. |
| UI-01 | Medium / full product acceptance | Research Chromium fixture tests are not authenticated full-app browser/device or screen-reader acceptance. Firefox/WebKit, real broker UI, Telegram, stream reliability and operator workflow acceptance remain unverified. |
| V2-01 | High / cross-repository integration | V2 main `c9deda989272198d2e15bbe37545a15c7e1ffec9`, draft #15 `725f7ebbfd0ee7e5b52174375525a759e5696e23`, #21 `49a58f018815f865698a720f1972f91a6c28e601`, #29 `cdf10851d5995a7d1f60714ee3ff5ad381aeafc1`, #30 `92e9f05fc791bf1a293d52907d4de4aaccfa27dd` inspected. CanonicalExecutionService/SELL/global live gate exist; V2 drafts contain separate role/normalization/migration work. No V2 changes imported or certified here. Reconcile accepted contracts without a second execution authority. |

### Runtime / publication manifest (observational, not this draft's deployment)

Local and Cloudflare `sterling-build.json` both returned HTTP 200 with existing
frontend `d459570e0f50a2dd41154e82899886aef7078b8f` and backend-source fingerprint
`1cefe0402fccd9aefde1132313fc190c6f170bd11d3a97559058fc8dbd57be69`.
Observed URL: https://surveys-charges-conjunction-licensing.trycloudflare.com .
Backend health reported `5c609eb1a99398b7a70246f80c7937c2330eefc3`.
These observations are mutable and certify neither draft. No merge, deployment,
restart, backup replacement, credential entry, broker write or trading-history
change was performed. Live-entry settings, SHADOW and canonical execution source
remain unchanged; the running trading posture is not independently certified.

### Exact source and logs

Locked frontend install: `npm ci --ignore-scripts --no-audit --no-fund`; Node
24.22.2, npm 11.19.1, TypeScript 7.0.2, Vitest 5.0.3, Vite 8.3.4, React 19.2.6.
Backend runner: existing `py312-20261019-5dd83443` Python runtime; not a fresh
requirements-lock installation. This dependency-scope limitation remains explicit.
Logs are saved in workspace `handover-evidence-20261108/`; final exact-head reruns
are recorded in the PR and live To-do after commit. Before/after checks in this
report describe executed candidate-source tests, not a different-SHA certificate.
Nonfatal build chunk warnings and jsdom canvas/navigation notices are retained.

## Combined-head regression follow-up

Combined-head full regression found two inherited WorkspaceRouter assertions for
the retired ordinal workspace summary. They now verify actual granted workspace
counts and retain the hidden-workspace/access-request assertions. A separate
source review found that returning to Chain after its timer had paused could
admit cached quotes using the old clock until the next interval. Admission now
uses current wall time on every render. A mounted return-after-ten-minutes
regression passes (5/5 pane cases). Final combined SHA must be freshly tested;
parent-head passes do not certify this change.

## Main broker-style design gate remediation

Final 23e1cedc regression ran 3326 frontend tests: 3325 passed and the SDL
literal ratchet failed. No full-suite pass is claimed for that head. Main's new
verification/account styles exceeded the existing font/radius limits. Converted
those sizes to existing tokens, keeping broker inputs at least 16px and preserving
44px touch controls. Three existing 8px rail radii use the same 8px token/fallback.
The budget is unchanged: font literals 2312/2312 and radius literals 1132/1133.
Static broker fixtures now load the actual SDL definitions. Five broker-layout
browser cases across portrait/landscape/keyboard viewports and 52 focused
design/rail/login/session tests pass on candidate source. Full exact-head
regression/build/browser reruns are required after source publication.

## Current main reconciliation

Remote Phase 1 advanced to `892ec7affcec938fa977c3fb427df3bc64ab179a` while
this continuation was paused; its sign-out and QA-tooling changes are retained.
Main was freshly pinned at `2c1cf2eeb4e1c23576effb88249e584d185b57b3` and
merged into this development branch. Media conflicts retain main's stronger
visible-control palette and separate navigation/browse geometry assertions.
Workspace tests retain current permission and hidden-destination coverage.
New theme/GitHub CSS uses existing tokens; unchanged budgets remain satisfied
(fonts2311/2312, radii1133/1133). Candidate build and 94 targeted regressions
passed before this merge commit. Final immutable-head build/full frontend,
backend/auth safety, broker/research browser and media results are saved in
the PR, live To-do and SHA-bound workspace manifests. Earlier passes certify
only their own source. Runtime values above are historical observations; use
the final handoff probe for current compatibility. No production action was
authorized by this development-branch merge.
