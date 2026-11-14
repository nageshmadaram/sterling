# Phase 2 independent research implementation evidence — 8 November 2026

PR #568, branch `feature/sterling-independent-research-phase2-20261108`.
Initial immutable head `00631f72cc77a0e5c38dbac8798232f0a4350c19`.
PR base reported `5c609eb1a99398b7a70246f80c7937c2330eefc3`.
No Phase 1 source imports or production navigation integration.

## Implemented features and defects

- Original portable configuration contract: version 1 JSON, explicit common
  underlying/date, validated legs and scenario prices, `manual-unverified`
  provenance. Reuses the existing fixed-point INR engine and its admission limits.
- Export requires a complete valid strategy. Copy/download user-owned JSON;
  import validates before replacing anything and requires confirmation over
  entered work. Cancel preserves work; editing JSON cancels pending confirmation.
- Reject extra fields (including credential/model-output fields), unknown schema
  versions, forged broker-provenance claims, invalid identity/dates/numbers,
  excessive legs/scenarios, unsupported precision and oversized input.
- No browser autosave, account storage, network API, order path or implied market
  data. Import is a user action on an explicitly manual file, not broker syncing.
- Browser Axe found a serious mobile keyboard-access defect in the horizontal
  scenario table. Added a named focusable scroll region and focus indicator.
- Added original light/dark browser fixtures at all five requested widths,
  keyboard replacement confirmation, WCAG 2A/AA checks and network-write refusal.
  Research styles use existing design tokens; no budget increase.

## Executed validation before final-head rerun

| Gate | Result / scope |
|---|---|
| Full TypeScript + production build | PASS with repository lockfile dependencies |
| Research/model + SDL | PASS: 6 files / 44 tests (41 research tests + 3 design-token tests) |
| Full frontend | PASS: 371 files / 3260 tests on candidate source |
| Chromium responsive + keyboard + Axe | PASS: 10/10, 320/375/768/960/1440 × light/dark; no API traffic |
| Native broker/backend integration | NOT APPLICABLE to this offline standalone feature; shared future integration remains UNVERIFIED |
| Independent math/security/financial review | UNVERIFIED; no claim of certified financial correctness |

Commands: `npm run build`; `npm run test -- --run --maxWorkers=4`;
`npm run test -- --run src/features/independent-research tests/sdl.test.ts --maxWorkers=2`;
`npx playwright test -c playwright.research.config.ts`.
Original 34-test isolated evidence remains historical; this run used the actual
full-application lockfile rather than the previous separate TypeScript 5.9 workspace.

## Numbered user verification (standalone fixture, not deployed)

1. Run the isolated browser fixture using `playwright.research.config.ts`. Enter
   underlying NIFTY, expiry 2026-12-31, one long call K=100/premium=10, one contract,
   one unit and fee=0. Verify break-even 110 and unbounded call profit.
2. Enter scenarios 90,110,150 and a chart maximum. Open Save or restore assumptions
   and prepare JSON: only manual inputs appear; no broker identity or computed P&L.
3. Edit a strike; import saved JSON. Cancel keeps the edit; confirm restores the
   saved assumptions and clears single-price/chart state. Add a leg to verify IDs
   remain distinct. Invalid/oversized/extra-field JSON cannot be imported/downloaded.
4. On 320/375/768/960/1440 light/dark, navigate confirmation by keyboard and focus
   Scrollable scenario results; no horizontal page overflow. No network request
   or live trading authority is introduced.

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
| MAIN-01 | High / target integration | Initial main `dbe3c60aa53e1211681ff74db7daba9c91bd9f38` advanced during work through `b28c68b8786eba1ccf8f621ffbaa920df4e89459`. Neither PR branch was force-updated/rebased onto concurrent work. Pin a stable target, integrate and rerun applicable tests before acceptance. |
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
