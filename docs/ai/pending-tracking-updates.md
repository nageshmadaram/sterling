## Arc strategy and backtest reliability RCA — 25 November 2026

- Status: pending, source-only audit recorded on branch `audit/strategy-backtest-root-causes-20261125`; live Arc > To-do unavailable for authenticated write/read-back.
- Ledger: `docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md`
- Expanded engine/lifecycle/economic diagnosis: `docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md` (ARC-STRAT-015 to ARC-STRAT-033; verified-code vs historical vs unknown status).
- Product naming: Arc is the user-facing workspace; internal Kite/KITE API and code identifiers retained for compatibility.

```sterling-work-record
{
  "id": "pending:arc-strategy-reliability-audit-20261125",
  "status": "pending",
  "title": "Arc strategy creation, entry/exit and backtest reliability root-cause audit",
  "branch": "audit/strategy-backtest-root-causes-20261125",
  "goal": "List evidence-backed Arc strategy, backtest and execution defects; distinguish confirmed source findings from reported unverified failures; prepare remediation without impacting live broker operations.",
  "scope": "Documentation only: historical data provenance, exact instrument identity, multi-symbol scope, research strategy mapping, synthetic tests, CRUD/entry-exit runtime investigation, and verification plan. No live trading or broker mutations.",
  "blocker": "Authenticated Sterling operator backend/database required by scripts/sterling_todo.py is not attached to this chat; therefore live Arc > To-do create/update and read-back cannot be verified.",
  "plan": [
    "Document code-confirmed problems and their source references in the Arc RCA ledger.",
    "Prevent real-data historical performance reports from silently using synthetic or NIFTY 50 proxy candles; implement on a separate reviewed code branch.",
    "Investigate user-reported strategy create, edit, save and version activation with real redacted API and database evidence.",
    "Trace sample signal, entry, fill, protective exits and realized P&L through research and paper journals; validate exact instrument metadata.",
    "Add negative tests and walk-forward out-of-sample research acceptance before suggesting profitable configurations."
  ],
  "verification": [
    "1. On GitHub, inspect docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md and verify the evidence classification.",
    "2. In Arc > To-do, locate or create the real item with this goal, issue list, plan and current state; read back its genuine saved ID.",
    "3. Run missing-provider and unsupported-instrument backtest cases in a sandbox; expect fail-closed errors rather than invented results.",
    "4. Use simulated credentials and deterministic fixtures to verify create, edit, versioning, entry and exit state without live orders."
  ],
  "validation": [
    "Reviewed committed source on main SHA b535eca9bbcfc840f6f421404b0b447d9b925552 for historical source fallbacks, instrument proxy, multi-instrument UI payload, strategy filter, and tests.",
    "Confirmed source findings and separately marked user symptoms and hypotheses in the RCA ledger. No tests have been run for this audit.",
    "No production merge, deployment, broker access, order action, credential change or SAFE_MODE mutation performed."
  ],
  "reconciliation": "Once authenticated Sterling operator runtime is available, search Arc > To-do for existing matching entry; create or update, save full ledger references and checks, read back real 12-character ID, then mark record reconciled with todo_id. Do not invent success or an ID."
}
```

User summary: Document Arc strategy and backtest reliability defects, with verified source causes and user-reported gaps.
User detail: Identify synthetic replay, wrong-instrument proxy, misleading real-data labels and incomplete multi-asset research.
User detail: Track strategy create/edit, entry/exit and reported P&L gaps separately until reproduced.
Why it matters: Research results must reflect verified instruments, historical prices and actual trade behavior.

Delivery status: Source-only documentation on an audit branch. Live Arc > To-do reconciliation, tests, review, merge and deployment remain pending.
Verification: 1. Read ledger and compare linked source SHA. 2. Reconcile Arc To-do on authenticated host. 3. Run isolated negative and full regression checks before any code release.
Validation: Source inspection only; no claimed executed tests, production deployment or broker verification.

## Strategy reliability root-cause register — 25 November 2026

- Status: pending tracking; GitHub documentation committed on an isolated audit branch.
- Active task: record confirmed defects and unverified symptoms; no production changes.
- KITE > To-do: not saved, awaiting operator runtime access.
- Draft PR: [#829](https://github.com/nageshmadaram/sterling/pull/829), open and not merged.
- Documentation: [Strategy reliability root-cause register](../qa/2026-11-25/strategy-reliability-root-cause-register.md).

```sterling-work-record
{
  "id": "pending:strategy-reliability-audit-20261125",
  "status": "pending",
  "title": "Document strategy creation, entries/exits and backtest root-cause gaps",
  "branch": "audit/strategy-backtest-root-causes-20261125",
  "goal": "Create a source-grounded prioritized issue register for genuine market-data provenance, symbol identity, strategy authoring and signal/entry/exit/economic validation; make it visible for KITE To-do reconciliation.",
  "scope": "Documentation-only: docs/qa/2026-11-25/strategy-reliability-root-cause-register.md and this deferred KITE To-do work record. No production code, live order, broker state, release, or execution setting changes.",
  "blocker": "Live operator KITE To-do requires the configured backend runtime and database. The available connected cloud box was inaccessible because its wallet had insufficient credits. GitHub access exists, but it cannot write or read back the operator's local To-do database.",
  "plan": [
    "Register confirmed source defects SR-01 to SR-09 and user-reported investigations SR-10 to SR-12 in a dated, linkable document.",
    "Record concrete root causes, priorities, evidence locations, affected endpoints and failure-mode-specific acceptance checks.",
    "Prioritize fail-closed real-data sourcing and exact-symbol candle provenance before backtest performance comparisons.",
    "Reproduce strategy create/edit/save/readback and signal-to-exit lifecycle defects without touching live orders.",
    "Reconcile pending work into KITE > To-do and read back the saved ID when the actual runtime becomes accessible."
  ],
  "verification": [
    "Open docs/qa/2026-11-25/strategy-reliability-root-cause-register.md on audit/strategy-backtest-root-causes-20261125. Expect a twelve-item severity/status/evidence table plus acceptance gates.",
    "Inspect this matching pending record and draft PR: expected label 'Documentation only', no modifications of engine or broker controls.",
    "After KITE To-do runtime access is restored: find or create one To-do item with this goal and document link, save it as in_progress, then read it back; record the actual 12-character ID here.",
    "Upon remediation, run focused negative tests: offline provider must error without P&L; SBIN must never use NIFTY candles; comparative endpoint must honor authentic data.",
    "Reproduce reported CRUD and entry/exit flows using test or paper accounts, preserving SAFE_MODE, kill switch and order authorization."
  ],
  "validation": [
    "Confirmed from GitHub source: market-data fallback to generated OHLCV, unknown Kite symbol fallback to NIFTY token, silent provider exception handling, Python hash seeded synthetic output, and permissive API test of SBIN->NIFTY replay.",
    "Confirmed from GitHub source: Adaptive Edge comparison reuses the same candle loader; unified frontend only exposes SuperTrend and EMA Trend; release-scope restricts normal live originators.",
    "Strategy authoring defects, bad trade fills and loss root causes remain unverified user reports; no reproducible runtime evidence fetched.",
    "Audit document committed on isolated GitHub branch and read back.",
    "Not run: backend pytest, frontend Vitest, live KITE To-do save/readback, real market ingestion, paper/live execution, merge or deployment."
  ],
  "reconciliation": "When operator environment is available, query KITE > To-do for existing matching work, create/update the real item with branch, issue register, verification and PR link, read it back to confirm persistence; mark this record reconciled and write the actual saved todo_id, preserving history."
}
```

## Latest main back to green (broker research import cycle) — 18 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending.
- Branch: `ccr-a3c0944b-vfrf8f-main-green3`.
- Goal: every test passes on main after #720 to #728.
- Scope: `backend/app/api/v1/endpoints/broker_common.py` (new), `brokers.py`, `broker_research.py`, `backend/app/services/simulation/sim_client.py`, and three test files. No trading, order or risk logic.

```sterling-work-record
{
  "id": "pending:main-green-cycle-20261118",
  "status": "pending",
  "title": "Break the brokers/broker_research import cycle and repair three stale checks on main",
  "branch": "ccr-a3c0944b-vfrf8f-main-green3",
  "goal": "Four backend tests failed on main after #723 and #724; one exposed an import cycle between the native broker routers.",
  "scope": "Shared broker router pieces moved to broker_common.py; get_research_contract_metadata classified as a simulation read; route-auth allow-list entry for the provider OAuth callback; password-reset test reuses the seeded administrator.",
  "blocker": "The operator tracker runtime is not available in this cloud container.",
  "plan": [
    "Move BrokerRoute, Input, errors and live to broker_common.py so broker_research no longer imports brokers, which mounts it; brokers.py re-exports them.",
    "Classify KiteClient.get_research_contract_metadata (instrument-master read) in the simulation READ_ALLOWLIST with a test argument set.",
    "Allow-list GET /brokers/oauth/{broker}/callback in the route-auth check with its reason: one-time state plus HttpOnly cookie from an authenticated begin-login.",
    "Password-reset test: reuse the administrator bootstrap() seeds, since usernames are read from the database since #724."
  ],
  "verification": [
    "Import app.api.v1.endpoints.broker_research on its own; expect no ImportError.",
    "Run the backend suite; expect no failures."
  ],
  "validation": [
    "Targeted: 575 passed (simulation, route auth, password reset, native brokers). Frontend on this main: 3,972 passed in 424 files, tsc passed.",
    "Full backend suite 13,842 passed, 30 skipped, 0 failed."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Main back to green — 18 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending.
- Branch: `ccr-a3c0944b-vfrf8f-main-green`.
- Goal: every backend and frontend test passes on `main`.
- Scope: `backend/app/api/v1/endpoints/kite.py` (callback page brand colour), `backend/app/services/simulation/sim_client.py` (strict reads), `backend/tests/test_kite_auth_persistence.py` (reads #726's named theme colours), `frontend/src/sdl/literal-budget.json`, `docs/design/sdl-literal-debt-20261118.md`.

```sterling-work-record
{
  "id": "pending:main-green-20261118",
  "status": "pending",
  "title": "Bring main back to green: callback brand colour, simulated strict reads, recorded colour debt",
  "branch": "ccr-a3c0944b-vfrf8f-main-green",
  "goal": "Three checks were red on main after other merges: the Kite callback page colours, the simulated client's signatures, and the design-literal budget.",
  "scope": "backend/app/api/v1/endpoints/kite.py, backend/app/services/simulation/sim_client.py, frontend/src/sdl/literal-budget.json, docs/design/sdl-literal-debt-20261118.md. No trading, order or risk logic.",
  "blocker": "The operator tracker runtime is not available in this cloud container.",
  "plan": [
    "Callback page: use the brand orange theme.ts now defines (#ff5722) so the page matches the app.",
    "Simulated client: accept strict on get_orders and get_positions_raw like the real client, so strict callers such as the Telegram desk work for simulation tenants.",
    "Literal budget: #726 was measured before #721 merged; record exactly what #721 added (lightV2.css, catalog.ts) and document it.",
    "Dependencies: #697 bumped react to 19.3.1 but left react-dom at 19.2.6 (React refuses mismatched versions; 265 test files failed to load). #711 fixed it on main during this work; verified with both at 19.3.1."
  ],
  "verification": [
    "Run the backend and frontend suites; expect no failures.",
    "Complete a Kite login; the callback page uses the current Sterling orange."
  ],
  "validation": [
    "Full frontend Vitest 3,671 passed in 418 files with react and react-dom both 19.3.1 (265 files failed to load before); tsc and the production build passed; the built app renders in Chromium with no React version error.",
    "Full backend suite 13,709 passed, 0 failed with these backend fixes; the theme-token test was rewritten for #726's named colours and passes."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Administrator daily-loss limit per Sterling user — 18 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending.
- Branch: `ccr-a3c0944b-vfrf8f-daily-loss`.
- Goal: the owner's chosen design — the administrator sets each Sterling user's daily-loss limit; users may only be stricter; a halt holds for the day until the administrator resumes; the administrator may switch it off only until the end of the day.
- Scope: `backend/app/services/live_safety.py`, `backend/app/api/v1/endpoints/sterling_users.py`, `backend/app/api/v1/endpoints/kite.py`, wording in `live_runtime.py` and `kite_engine/service.py` (flatten acts only on a breach that holds now), `frontend` daily-loss panels, tests. No order, exit, drawdown or risk_pct code.

```sterling-work-record
{
  "id": "pending:daily-loss-admin-limit-20261118",
  "status": "pending",
  "title": "Administrator daily-loss limit per Sterling user, stricter-of-two, day-long halt with Resume today",
  "branch": "ccr-a3c0944b-vfrf8f-daily-loss",
  "goal": "Regular users own the live accounts, but loosening the daily-loss limit was administrator-only on the caller's own account, so nobody could size a user's limit. Implement the owner's chosen design.",
  "scope": "live_safety daily-loss configuration and state; administrator routes under /api/v1/auth/users/{id}/daily-loss; account route rules; Administration and Kite settings panels; tests and the e2e harness (operator is now a regular user). No order, exit, drawdown, risk_pct or correlation code.",
  "blocker": "The operator tracker runtime is not available in this cloud container.",
  "plan": [
    "In force: the stricter of the administrator's limit (shipped default until set) and the user's own; simulation tenants unchanged.",
    "Users may be stricter and undo their own tightening up to the administrator's limit; never past it and never off.",
    "A halt holds for the rest of the IST day; loosening or a recovering mark does not reopen; Resume today does, and it re-engages on a new breach. Flatten-on-breach acts only on a breach that holds now.",
    "The administrator can switch it off only until the end of the day; every administrator decision is audited with a reason.",
    "Existing user limits looser than the default are carried over once as the administrator's limit, so no limit in force changes on deploy."
  ],
  "verification": [
    "Administration > Users > a user > Daily loss: set a limit with a reason; the user's Kite settings show it and refuse a looser value.",
    "As the user set a stricter limit; it binds at once. Reach the limit; new entries stop; raise the limit; entries stay stopped; Resume today reopens them.",
    "Switch off until end of day; it is back on the next day. Exits are never blocked."
  ],
  "validation": [
    "New backend tests (12) for every rule above, account-route tests updated, e2e harness now a regular user with administrator-set limit: all 33 e2e pass, including the two administrator-login tests that failed since the Kite login rule.",
    "Frontend: user panel 9 tests and Administration panel 5 tests; tsc passed. Full suites recorded in the pull request."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Release evidence tracker and CI diagnosis — 14 November 2026

- Status: pending; draft review. Source and local validation only; not deployed.
- Branch: `feat/release-evidence-tools-20261114`.
- Production and broker release authorization: NO-GO.

```sterling-work-record
{
  "id": "pending:release-evidence-tracker-20261114",
  "status": "pending",
  "title": "Read-only release evidence tracker and CI failure classification for Sterling tools",
  "branch": "feat/release-evidence-tools-20261114",
  "goal": "Track source, CI, frontend/backend compatibility, Cloudflare and independent safety evidence for Sterling and Sterling V2 without authorizing any merge, deploy or trade.",
  "scope": "Authenticated read-only /ops release-tracker and cross-repository exact-head evidence, frontend Tools navigation, CI classification, tests, and release documentation only. No trading, broker, position, GTT, approval or deployment mutation.",
  "blocker": "The live operator To-do tracker cannot be reconciled from this isolated cloud worktree. GitHub Actions jobs have not started because GitHub reports failed account payments or an insufficient spending limit; independent PR review, provider CI, and host deployment evidence remain outstanding.",
  "plan": [
    "Resolve the latest current main and PR heads using read-only allowlisted GitHub App access.",
    "Classify provider-failed jobs only from diagnostic evidence, including explicit payment-or-spending ambiguity, and never infer a runner failure from job-not-started alone.",
    "Display immutable source identifiers, conservative release gates, runtime observations, acceptance checklist and historical observation limits.",
    "Run isolated frontend/backend regression checks; keep the PR draft and production safety protections unchanged until independent approval."
  ],
  "verification": [
    "Use the Tools Release Tracker page with an authorized GitHub viewer; current head SHA must be resolved for Sterling and Sterling V2 or marked unverified on access failure.",
    "Inspect GitHub checks for a billing-or-spending ambiguous annotation; expected combined classification and no claim that application tests ran.",
    "Inspect frontend, backend and Cloudflare identity fields. An unknown value must remain unverified; no UI checkbox can approve deployment or broker live execution.",
    "On exact PR head, run the documented release work-record gate and relevant regression checks."
  ],
  "validation": [
    "Previous exact-head review: 34 targeted frontend tests, 19 backend tests and a frontend production build passed in the isolated Box worktree.",
    "New focused classification tests prove job-not-started without cause is unclassified and combined payment/spending wording remains ambiguous.",
    "GitHub Actions is blocked before test execution by GitHub account payment or spending-limit restriction; remote CI is not certified.",
    "No merge, Cloudflare publication, host restart, broker interaction, or live trading was performed.",
    "Extended GitHub-viewer, release, route authorization and tracker regression: 121 backend tests passed; 38 frontend tracker/navigation tests passed; TypeScript passed.",
    "Release-operation regression: ambiguous GitHub payment/spending-limit check-runs now appear in the P0 next-action list, with tests proving no fictitious executed jobs or no-runner diagnosis; scoped TypeScript and 19 frontend tracker/model tests passed."
  ],
  "reconciliation": "Create or locate the authentic KITE To-do item for the release evidence tracker; save the full record, read back its 12-character ID, and update this pending record to reconciled. Do not fabricate tracker IDs."
}
```

## One administrator switch for a Sterling user's Kite credentials — 14 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending.
- Branch: `ccr-a3c0944b-vfrf8f-kite-login-rule`.
- Goal: the owner's rule — the administrator has no Kite logins; one per-user switch lets a Sterling user log in and add, edit, update or delete their own Kite credentials, and turning it off removes all of that.
- Scope: `backend/app/core/kite_login_access.py`, `backend/app/api/v1/endpoints/kite.py`, `backend/app/api/v1/endpoints/kite_login_credentials.py`, `frontend/src/components/kite/ConnectPane.tsx`, tests. No trading, execution, risk or broker-order code.

```sterling-work-record
{
  "id": "pending:kite-login-switch-20261114",
  "status": "pending",
  "title": "Make the administrator's Kite login switch the only control over a Sterling user's own Kite credentials",
  "branch": "ccr-a3c0944b-vfrf8f-kite-login-rule",
  "goal": "Owner's rule: administrators have no Kite logins; one per-user switch grants a Sterling user login plus add, edit, update and delete of their own Kite credentials; switched off, none of these work.",
  "scope": "backend/app/core/kite_login_access.py, backend/app/api/v1/endpoints/kite.py, backend/app/api/v1/endpoints/kite_login_credentials.py, frontend/src/components/kite/ConnectPane.tsx and their tests. No trading, execution, risk or order code.",
  "blocker": "The operator tracker runtime is not available in this cloud container.",
  "plan": [
    "One backend rule, require_credential_management: a Sterling user needs only the Kite login grant; the administrator keeps its existing configuration-policy path.",
    "Apply it to add, edit and delete of Kite accounts and to saving and removing saved logins; delete is no longer administrator-only.",
    "Frontend: Add, Edit and Remove follow the same switch; messages name the switch.",
    "Report, not change: two administrator-login e2e tests, and that nobody can loosen a regular user's daily-loss limit."
  ],
  "verification": [
    "As administrator, turn Kite login off for a Sterling user; as that user, expect no Add, Edit or Remove and 403 from the API.",
    "Turn it on; as that user, add, edit and remove their own Kite account and saved login; another user's account is not found.",
    "Turn it off again; expect refusal immediately."
  ],
  "validation": [
    "Backend: new switch test (off refuses add/edit/delete even with a legacy broker grant; on works with no broker grant; owner scoping; revocation); account and credential suites pass.",
    "Frontend: account card tests rewritten for the switch, 12 of 12; full Vitest 3,594 passed; tsc passed.",
    "Full backend suite result is recorded in the pull request."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Backend test debt and profile security ordering — 14 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending.
- Branch: `ccr-a3c0944b-vfrf8f-test-debt`.
- Goal: the backend suite passes on a clean checkout, except tests that need a product decision.
- Scope: `backend/app/api/v1/endpoints/profile.py` (read the caller's token before committing a security edit) and backend tests only.

```sterling-work-record
{
  "id": "pending:backend-test-debt-20261114",
  "status": "pending",
  "title": "Repair stale backend tests and stop a profile security edit committing before its token is read",
  "branch": "ccr-a3c0944b-vfrf8f-test-debt",
  "goal": "30 backend tests failed on main; CI could not show it because GitHub Actions has not started steps. Fix the stale tests, make clock-dependent tests hermetic, and fix the one real defect found.",
  "scope": "backend/app/api/v1/endpoints/profile.py; backend/tests: conftest.py, feature_grants.py, e2e_live/machine.py, test_kite_auth_persistence.py, test_kite_completeness_router.py, test_kite_login_preflight.py, test_public_access_stack.py, test_sterling_users.py, test_workspace_visibility.py, unit/test_experience_features.py, unit/test_snapback_live_health.py.",
  "blocker": "The operator tracker runtime is not available in this cloud container.",
  "plan": [
    "Kite login: give tests that log in the administrator-issued login grant through a kite_login marker and grant_kite_login helper; administrators can never hold it.",
    "MFA: fixtures that build identity storage by hand also create the MFA tables, as bootstrap() does in production.",
    "Clock: the e2e harness and two live-health tests stub the NTP probe; the clock gate keeps its own dedicated tests.",
    "Profile: decode the caller's access token before writing, so an unreadable token returns 401 with nothing changed instead of a committed change and a 500.",
    "Leave the two e2e tests where the administrator logs in to Kite failing and report them: they need a product decision."
  ],
  "verification": [
    "Run the backend suite; expect only the two administrator-login e2e tests to fail.",
    "POST /profile/security without a readable bearer token; expect 401 and the username and password unchanged."
  ],
  "validation": [
    "28 of the 30 previously failing tests pass; a new test covers the profile 401 path.",
    "Full backend suite result is recorded in the pull request."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Backend boot failure from systemd-inhibit — 14 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending.
- Branch: `ccr-a3c0944b-vfrf8f-keep-awake`.
- Goal: the backend must start on the first attempt after a reboot.
- Scope: `scripts/sterling_keep_awake.sh`, `scripts/install_keep_awake.sh`, `scripts/keep_awake_dropin.py`, `deploy/systemd/sterling-keep-awake.service`, a comment in `deploy/systemd/sterling-backend.service`, and tests. No backend, trading, execution or broker code.

```sterling-work-record
{
  "id": "pending:keep-awake-boot-20261114",
  "status": "pending",
  "title": "Start the backend outside systemd-inhibit so a refused lid-switch lock cannot fail it at boot",
  "branch": "ccr-a3c0944b-vfrf8f-keep-awake",
  "goal": "After every reboot the backend's first start failed with systemd-inhibit Access denied and came up only on systemd's 10 s retry; the backend must start first time.",
  "scope": "scripts/sterling_keep_awake.sh, scripts/install_keep_awake.sh, scripts/keep_awake_dropin.py, deploy/systemd/sterling-keep-awake.service, deploy/systemd/sterling-backend.service comment, scripts/tests/test_keep_awake_dropin.py. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container; no backend runtime or database is mounted.",
  "plan": [
    "Move the sleep, idle and lid-switch locks into their own user unit that retries until logind allows them, holding the sleep and idle locks it is allowed meanwhile.",
    "Rewrite the host drop-in so ExecStart runs the supervisor directly, keeping the command exactly, with a backup and a rollback.",
    "Refuse a backend restart during NSE hours; verify with unit tests and a dry run against fake systemctl."
  ],
  "verification": [
    "On the host run scripts/install_keep_awake.sh --restart outside market hours; expect the drop-in diff, sterling-keep-awake.service enabled, and the backend live.",
    "Run systemd-inhibit --list and expect a sterling lock for sleep:idle:handle-lid-switch.",
    "Reboot; journalctl --user -u sterling-backend shows no Failed to inhibit line and a single start."
  ],
  "validation": [
    "Unit tests 9 of 9: drop-in rewrite keeps the backend command exactly, is idempotent, refuses unrecognised files; keep-awake loop holds the full lock when allowed and falls back to sleep:idle with retry when refused.",
    "Installer dry run against a fake home and systemctl: rewrite with backup, enable, restart and health wait; rerun is a no-op; rollback restores the original byte for byte; a weekday 10:15 IST run refuses the restart.",
    "Not verified: a real reboot on the host."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```



## Chip clipping, sign-in theming and brand-orange contrast — 13 November 2026

- Status: pending; local implementation and validation complete. Live tracking
  reconciliation remains pending. Not merged and not deployed.
- Branch: `ccr-a3c0944b-vfrf8f`.
- Goal: close the remaining gaps found during the Meridian review.
- Scope: `SignalBoard.tsx` (instrument cell container), `LoginGate.tsx` (apply the saved theme before sign-in), Meridian token and stylesheet changes, tests and docs. No backend, trading, execution or broker change.

```sterling-work-record
{
  "id": "pending:chip-signin-brand-20261113",
  "status": "pending",
  "title": "Fix the ALGO BLOCKED chip clipping, theme the sign-in screens, and cover the brand orange in Higher contrast",
  "branch": "ccr-a3c0944b-vfrf8f",
  "goal": "Close the gaps found while reviewing Meridian: a clipped status chip, sign-in screens ignoring the saved theme, and one remaining contrast finding.",
  "scope": "frontend/src/components/kite/board/SignalBoard.tsx, frontend/src/components/auth/LoginGate.tsx, frontend/src/styles/meridian.css, frontend/src/styles/meridianTheme.ts, their tests, DESIGN.md and the plan. No backend, trading, execution or broker code.",
  "blocker": "The operator tracker runtime is not available in this cloud container: scripts/sterling_todo.py fails on a missing pydantic_settings module, and no backend runtime or database is mounted.",
  "plan": [
    "Chip: bound the instrument cell content to the cell and let its pills wrap, instead of shrinking the contract name.",
    "Sign-in: apply the saved appearance from LoginGate for every phase except ready, so WorkspaceRouter still owns the theme once the app is shown.",
    "Higher contrast: include the Kite brand orange used as text; keep a single literal for the deep orange so the literal ratchet stays at its budget.",
    "Verify with synthetic data and rendered screenshots, add tests that fail without each fix, and re-run the suites."
  ],
  "verification": [
    "Open KITE with the SuperTrend engine on and a row that automatic entry blocked, in a default-width Signals dock; expect the full contract name and the ALGO BLOCKED chip, the chip on a second line if it does not fit.",
    "Choose a non-default theme, sign out, and open the sign-in page; expect that theme, not the default Light or Dark.",
    "Turn on Meridian Higher contrast and open PCR; expect the selected tab in a deeper orange, readable."
  ],
  "validation": [
    "Chip: measured with a blocked row in a 186 px instrument cell; before, the chip showed as AL; after, the name is unclipped and the 78 px chip is inside the cell. A first version that shrank the name hid the strike and was replaced by the wrapping version.",
    "Sign-in: data-appearance was unset on the sign-in page for every preset before; after, all eight themes apply at 390 and 1440 px with no contrast findings and no horizontal overflow. Four tests added; three fail without the fix.",
    "Higher contrast: all five KITE tabs audit with zero findings in Meridian and Meridian Dark; PCR went from one finding to none.",
    "Unit 3,456 passed (392 files); tsc passed; ui:meridian 5 of 5; SDL literal counts equal to the budget. E2E results recorded in the pull request.",
    "Not verified: real broker data, real devices, and the production host."
  ],
  "reconciliation": "Find or create the real KITE To-do item, save these details, read it back, set this record to reconciled and add the real todo_id."
}
```

## Sterling Control

```sterling-work-record
{
  "id": "pending:sterling-control",
  "status": "pending",
  "title": "Implement Sterling Control interface",
  "branch": "feat/sterling-control",
  "goal": "Close the remaining Sterling Control implementation and validation gaps, then merge, publish source, and deploy through existing compatibility gates.",
  "scope": "Control frontend and preservation gaps; current main synchronization; supported authentication flows; overlay, responsive and workflow validation; authorized PR merge, source publication and frontend-only deployment.",
  "blocker": "The live KITE operator runtime/database and the Sterling deployment service host are unavailable. Public build metadata returns HTTP 403 here. GitHub source access works; do not invent a tracker item or deployment.",
  "plan": [
    "Inspect current main, actual authentication contracts and the remaining ledger",
    "Fix implementation gaps and verify supported routes/states in both themes",
    "Run current release checks and save a reviewable PR with actual remaining access blockers",
    "Merge and publish source, then use the existing frontend-only gate and verify running build identity; preserve trading and backend operational state"
  ],
  "verification": [
    "Open the local review build and select Sterling Control Light or Dark in Appearance",
    "Use sidebar and keyboard search to open permitted destinations; denied direct routes must remain denied",
    "Check phone navigation, account settings and existing broker safety messages without sending orders"
  ],
  "validation": [
    "Source published through PR #670: https://github.com/nageshmadaram/sterling/pull/670. Current main through 86ebbaa56 preserved; consult the PR for authoritative merge and deployment status.",
    "Complete frontend unit run: 3,610 passed across 414 files. Complete Control browser matrix: 42 passed. Backend authentication/configuration/release selection: 48 passed.",
    "Media: broad run 110/114 passed; all four corrected cases plus one new focus regression passed in the final eight-case selection, with three continuity/player-close cases repeated. This verifies 115 unique cases across runs. Final affected media units: 22 passed.",
    "Production build/TypeScript, 10 parser cases, current-main incremental guidelines, SDL generation/literal budgets and PR whitespace checks passed. Standalone exports are deterministic. Critical backend/API/build/preference transport contracts are unchanged against main.",
    "Current preview/screenshots, navigation map, complete token export, component contracts, source inventory and preservation ledger are saved in docs/design/sterling-control/. Preview business mutations return HTTP 423.",
    "GitHub workflows failed before job steps were recorded; remote CI is not claimed to pass and protections remain unchanged. No running Sterling deployment host or live KITE operator tracker is attached. Public build metadata returned HTTP 403.",
    "Deployment and running release-log verification require the actual compatible Sterling service host. Native adaptation is the requested documented plan; physical-device and real broker/provider acceptance require those environments."
  ],
  "reconciliation": "When the operator runtime is available, find/create the real KITE To-do, save the goal, branch, release explanation, verification and actual results, read it back, then mark this record reconciled with its real todo_id."
}
```

User summary: Add Sterling Control Light and Dark with consistent workspace navigation and readable data surfaces.
User detail: Preserve current main features, scoped permissions, domain handlers, saved choices and media ownership.
Why it matters: Make navigation and account setup consistent across screen sizes.

Delivery status: Source published through PR #670; its GitHub state records normal merge progress. Production deployment is unverified because the service host is unavailable. Live tracker reconciliation remains pending.

Verification: 1. Build and run the isolated preview on localhost:5186/hub; select Sterling Control in Account Appearance. 2. Open Trading, Data, Backtest and account settings in both themes. 3. Check denied routes, drafts and nested Back behavior using synthetic fixtures; expect HTTP 423 for preview business mutations.

Validation: 3,610 frontend unit cases, 42 Control browser cases, 48 backend cases and 10 parser cases passed. Broad media plus corrective/new selections verify 115 unique cases; the final affected media unit selection passed 22 cases. Build, guidelines, SDL/budget, deterministic exports and PR diff checks passed. See docs/design/sterling-control/validation.md for precise run boundaries and real-service limits.

## Telegram flow audit — 16 November 2026

```sterling-work-record
{
  "id": "pending:telegram-flow-audit-20261116",
  "status": "reconciled",
  "title": "Audit Telegram onboarding and read-only dashboard continuation PR 679",
  "branch": "fix/telegram-enrollment-flow-guidance-20261115",
  "goal": "Fix concrete onboarding, approval and read-only disclosure defects from 784d41048e5210421647ca9af04e875edcac8f98 without live trading or release changes.",
  "scope": "Telegram user policy, bot, read-only desk, administrator approval UI and regression tests; PR https://github.com/nageshmadaram/sterling/pull/679.",
  "blocker": "Initial deferred tracking was reconciled using the configured operator runtime without disclosing or editing credential fields.",
  "plan": [
    "Trace enrollment, administrator grants, scoped Kite reads and persisted signals.",
    "Fix confirmed gaps, add regressions, run isolated backend/frontend/build validation.",
    "Publish tested source to the draft PR and record exact evidence and release blockers."
  ],
  "verification": [
    "1. In an isolated reviewed build, connect using one-tap and manual enrollment; each Start creates a pending dashboard request with no grants.",
    "2. Switch invitation methods; the previous invitation must fail. Administrator explicitly approves read-only features.",
    "3. Change grants during an administrator edit or rotate the bot during an awaited read; stale permissions or private data must not be published."
  ],
  "validation": [
    "Final candidate: Python 3.12, pytest tests/test_telegram_*.py plus test_account_policy.py, test_configuration_policy.py, test_kite_auth_persistence.py, test_kite_router.py and test_kite_orders.py: 535 passed, 5 deprecation warnings in 128.78s. Clean environment, disposable state and mock integrations.",
    "Five Telegram frontend Vitest files: 34 passed. TypeScript and Vite production build passed; existing large-chunk advisory.",
    "Negative control on original 784d41048e5210421647ca9af04e875edcac8f98: targeted pre-strict regression selection exposed 12 backend failures and 3 stale-edit UI failures; 5 defensive malformed-position checks already passed.",
    "GitHub CI run 43728110890 job 132854375689 annotation confirms no start due to failed payments/spending limit; no independent submitted review. Source only, not merged/deployed; real bot/Kite/device and migration/restore acceptance pending.",
    "Final combined source including main security fix: 594 backend tests, 34 frontend tests, TypeScript and production build passed. Fresh rollback restore passed for two databases with no coverage gaps.",
    "Deployed backend and frontend dbf6b8f289091b10c3a66a890d9e537f70825cea. Four signed local/public health/build identity checks passed. Browser verified signed-in Notifications > Telegram workspace. Both broker REST inventories readable and two Telegram poll owners active.",
    "SAFE_MODE, frozen strategy manifest hashes and operator controls unchanged; live execution remains false. Known external holding untouched; no broker orders, credential changes, manual lease clearing or re-freeze. Existing live-feed WebSocket 403 warning remains."
  ],
  "reconciliation": "Completed: real KITE item 890ab2ea3553 is done and was read back; follow-up 8b9105ea246b is next for private Telegram/device acceptance. Preserve this historical record and use the real saved KITE ID for future work.",
  "release_explanation": {
    "User summary": "Close Telegram enrollment, approval and read-only data gaps.",
    "User detail": [
      "Manual and quick proofs queue requests without grants; invitation replacement invalidates old proofs.",
      "Administrator edits retain the reviewed revision; bot changes suppress awaited private reads.",
      "Strict Kite reads keep unavailable data distinct from empty accounts and show actual unrealized P&L.",
      "Malformed Gamma instruments no longer hide subsequent stored signals."
    ],
    "Why it matters": "Consistent onboarding and explicit approval preserve scoped private data access."
  },
  "delivery_status": "PR #679 merged and deployed as dbf6b8f289091b10c3a66a890d9e537f70825cea, verified locally and publicly. User explicitly waived independent review and skipped CI/CD for this manual release; GitHub protections unchanged. This reconciliation is documentation only and does not change the pinned deployed runtime.",
  "todo_id": "890ab2ea3553"
}
```

## Home-style warm primary button restoration — 17 November 2026

- Status: pending live tracker reconciliation, CI execution, approval and publication.
- Pull request: https://github.com/nageshmadaram/sterling/pull/691

```sterling-work-record
{
  "id": "pending:home-style-orange-actions-20261117",
  "status": "pending",
  "title": "Streamline mobile Sterling login and MFA with warm Home-style actions",
  "branch": "fix/home-style-primary-actions-20261117",
  "goal": "Replace oversized and competing login/MFA controls with one compact mobile-first sign-in flow, then apply accessible Home-tab warm styling while retaining password+TOTP security and recovery behavior.",
  "scope": "Public frontend/public/login.html and React LoginGate.tsx; frontend/src/styles/product.css, shared semantic orange-action tokens/styles, related account controls and synthetic accessibility/flow regression tests. No backend, database, broker, trading or order-routing changes.",
  "blocker": "Connected Box machine cannot start because its wallet is empty; there is no accessible Sterling host for build, mobile visual QA, deployment or public runtime identity checks. GitHub Actions report failures without usable executed test logs, and independent review is not established.",
  "plan": [
    "Make password and authenticator verification compact: one primary submit each, concise headings, stable field labels, visible focus, large touch targets, reduced vertical margins.",
    "Keep authenticator launch as an unobtrusive link; present one fallback recovery-switch action, with detailed help collapsed until requested.",
    "Preserve existing MFA auto-verification, setup QR/manual key, explicit recovery, reset/logout, clipboard permissions, session storage and Telegram challenge handling.",
    "Run targeted Node/Vitest/TypeScript/Playwright plus production frontend build, then complete required review and only the compatible frontend-only publication with exact SHA and Android evidence."
  ],
  "verification": [
    "1. On a 320–430px phone, password sign-in appears near the top without excessive blank space or horizontal scrolling and has one primary Continue button.",
    "2. Enter password with synthetic challenge: show only the relevant recovery method link; changing modes swaps 6-digit and 24-character requirements without automatic recovery submission.",
    "3. Verify in-app authenticator launcher is a quiet keyboard-accessible link; verify auto-submits six digits, explicit recovery submission, visible errors, and Start over clears the challenge.",
    "4. Check theme, contrast, focus, setup QR and recovery-code completion; compare reviewed exact SHA locally/publicly and inspect real Android screenshots before completion."
  ],
  "validation": [
    "GitHub branch source contains the standalone /login redesign, React fallback MFA redesign, shared warm-action styles, and focused synthetic Node/Playwright regressions.",
    "Static source audit found all 17 required control IDs, all five expected endpoint references and no missing login/MFA handler names in the scoped source.",
    "Static WCAG contrast ratios: light rest 4.925, hover 4.751, pressed 4.628; dark rest 9.863, hover 8.783, pressed 8.403.",
    "The connected Box host cannot start due to an empty wallet. GitHub Actions check failures have no runnable test evidence and Travis is not confirmed green; do not claim TypeScript, build or browser test pass.",
    "Public deployment identity, independent review, merge status, mobile screenshot acceptance and Sterling To-do reconciliation remain unverified."
  ],
  "reconciliation": "When the real Sterling To-do operator is available, find or create the corresponding To-do entry, save the exact user request, PR, acceptance checks and actual validation results, read it back, and only then replace this pending reference with a genuine saved ID."
}
```


## Mobile overlays, workspace state and PR delivery — 18 November 2026

- Branch: `fix/mobile-overlays-pr-trace-20261118`
- Pull request: https://github.com/nageshmadaram/sterling/pull/718
- Status: source repaired on draft PR; running app, exact-commit test execution, review and publication are unverified.

```sterling-work-record
{
  "id": "pending:mobile-overlays-pr-trace-20261118",
  "status": "pending",
  "title": "Repair Sterling mobile overlays, active workspace highlighting, and interactive PR delivery report",
  "branch": "fix/mobile-overlays-pr-trace-20261118",
  "goal": "Make phone account settings, workspace selection and GitHub PR reporting usable without horizontal clipping, duplicate scroll owners, lost selection or misleading release states.",
  "scope": "Frontend WorkspaceChooser and WorkspaceRouter, profile/theme preview CSS, PullRequestReportPane, DeliveryFlowView, ReleaseControlSection, dedicated responsive stylesheet and synthetic unit/e2e tests. No backend runtime, broker order or risk gate change.",
  "blocker": "Sterling's authenticated KITE To-do runtime and Ubuntu deployment host are inaccessible from this session; the assigned Box cannot be started because its balance is empty. GitHub Actions jobs did not start test steps, and Travis preflight rejected the missing work record.",
  "plan": [
    "Preserve the existing role/feature gates while giving the active workspace an accessible soft-orange selected state.",
    "Constrain profile, preview and chooser overlays to the phone visual viewport; give GitHub reporting one vertical touch-scroll owner.",
    "Bind the PR dropdown to both delivery stages and read-only exact-commit release evidence, retaining stale/unverified states.",
    "Correct required PR metadata, test the changed UI and static contracts, then use protected merge and the frontend-only publisher after exact release checks."
  ],
  "verification": [
    "1. On Android and iPhone at 320-430 CSS px, open account settings; scroll Appearance, Profile, Security and Sessions and verify no horizontal crop and every tab remains reachable.",
    "2. Open workspace chooser from Kite, Echo, Space and GitHub; the active destination has a pale-orange fill and a Current workspace label, while denied Kite remains unavailable.",
    "3. On GitHub, choose a PR number in the top dropdown; verify the seven-stage diagram and release evidence point to the same exact PR/SHA; try a stale/unavailable PR and expect unknown states.",
    "4. Scroll to the release controls on a phone; verify refresh, PR filters, workflow rows and manual PR lookup remain reachable and that the page cannot scroll horizontally.",
    "5. After any authorized merge and publication, compare the exact local/dev/public UI SHA to the merged main commit and confirm backend SAFE_MODE/HALT and broker state remain unchanged."
  ],
  "validation": [
    "Source audit found mobile overlay clipping, nested GitHub scroll ownership, missing active-workspace styling and independent PR selections; frontend-only changes and synthetic tests are staged in PR #718.",
    "GitHub Actions 7 workflows on initial candidate e5466d2982745c94380c4164375411791cf7b0eb recorded failures with zero available job steps; no passing tests can be inferred.",
    "Travis build 279209510 ran preflight, rejected missing work-record metadata; frontend fallback and trading-safety stages were canceled, not passing.",
    "Connected Box host is hibernated with no credits; local TypeScript, Vitest, Playwright, phone browser and release publisher have not run in this session.",
    "GitHub PR source and metadata are accessible; main branch-protection reads return HTTP 403 via the connected integration; current production identity is unverified."
  ],
  "reconciliation": "When access to the real KITE To-do returns, find or create its item for PR #718, save these goals, status, validation and blocker details, read back the saved 12-character ID, mark this record reconciled and retain its history."
}
```

## Sterling V3 experience foundation — 18 November 2026

- Status: draft PR #720, pending review; not deployed.
- Scope: login, shared chrome, information pages and permission-aware navigation only.

```sterling-work-record
{
  "id": "pending:experience-v3-20261118",
  "status": "pending",
  "title": "Sterling V3 branded entry, permission-aware workspace selection, shared information footer",
  "branch": "design/sterling-experience-v3-20261118",
  "goal": "Establish an original premium responsive design for sign in, MFA and shared navigation without revealing trading UI to accounts lacking a KITE grant.",
  "scope": "frontend auth presentation, shared footer/overlay styling, help/about routes, chooser Kite visibility and product documentation; no order/broker execution code.",
  "blocker": "Live Sterling To-do tracker and local host not accessible in this session; Box reports no credits. GitHub source can be reviewed, but automated tests and live acceptance have not run.",
  "plan": [
    "Add entitlement-neutral login/MFA brand frame and scoped styling.",
    "Add functional responsive information footer and About/Help pages.",
    "Hide unassigned KITE entries in chooser and unauthorized shell headings.",
    "Review source changes and run frontend checks on a working checkout before any release."
  ],
  "verification": [
    "Open /login on mobile and desktop; form fields and MFA/recovery paths remain functional, brand and footer display without trade information.",
    "Sign in as an account without KITE: chooser, header and footer do not expose trading or KITE; direct /kite is denied by policy.",
    "Sign in with KITE granted: chooser and footer expose KITE; Echo and Space remain available only when granted.",
    "Open the account menu on phone and desktop; check overlay focus, background scrolling, help/about links and 200% zoom.",
    "Run npm run build, unit and Playwright tests in a checkout; manually verify the exact published commit before promotion."
  ],
  "validation": [
    "Source-only review at branch creation; automated build, accessibility, browser acceptance, live host and deployment NOT RUN because no executable project checkout is available in this session.",
    "Backend code and broker execution untouched; no production release or approval implied."
  ],
  "reconciliation": "Use the existing KITE > To-do to create/find the tracked item; save the goal, branch, PR, evidence and blockers and read it back; mark this record reconciled with the actual saved todo_id."
}
```


### Sterling V3 draft PR review update — 18 November 2026
- Draft PR: https://github.com/nageshmadaram/sterling/pull/720
- Latest reviewed source commit: `595d2046cb3c1058c7ca8ceea106c83ae53f4f9c`.
- Implemented on the feature branch: editorial authenticated overview, visible active workspace selector, permission-filtered footer navigation, compact account menu advanced themes, dialog state and mobile scroll safeguards.
- GitHub Actions on this commit: frontend typecheck, Vitest, Work record and mobile checks show failure **without any recorded job steps** (0 steps in GitHub job details; each finished within seconds). They are not successful tests and they do not establish application-code failures. The reason the platform did not run these steps is unverified.
- Travis pull request build: created/queued; no passing result established.
- Local executable checkout: unavailable; Box cloud computer access refused due exhausted wallet. Build, browser and live-host acceptance not run.
- Remaining: run local frontend build/tests, audit modified CSS against existing presets and iPhone Safari, test the new menu and selector, page-by-page migrate KITE/Echo/Space/Administration, and secure independent release approval.
- Release: PR remains draft, unmerged, undeployed. Broker execution remains blocked.


### Sterling V3 phase-3 acceptance register — 18 November 2026

- PR: https://github.com/nageshmadaram/sterling/pull/720 (draft; not merged/deployed).
- Source implementation commit: `34cab8d1d75a6b1c86d8cdbf2e5aadfd8e5504f8` (documentation commits followed).
- Workstream 1: Public login/MFA reused and new 320–1440px public-route Playwright cases authored; actual frontend build and MFA/device acceptance **NOT RUN**.
- Workstream 2: Shared KITE module typography, cards, focus and responsive settings CSS added; new protection prevents unassigned direct KITE URLs applying the KITE skin, browser title or persisted workspace. Internal data-heavy modules have **NOT** received full physical-device acceptance.
- Workstream 3: Echo/Space studio headers and mobile/landscape presentation upgraded without changing protected iframe lifecycle. WebKit/Chromium touch tests authored for one active player, drawer continuity and workspace transitions; real playback/fullscreen **UNVERIFIED**.
- Workstream 4: Administration directory and GitHub PR layout upgraded. PR selector now preserves a validated ID in `?pr=...` and synchronizes delivery stages and Release Control, with unit and mobile browser tests authored; executed test evidence **MISSING**.
- Workstream 5: Responsive acceptance specs added, including mobile device emulation and short public viewports. Native iPhone Safari/Android, zoom, screen-reader and axe acceptance **PENDING**.
- GitHub check evidence for source SHA: 17 failure conclusions; Frontend Type Check, Vitest, Work record and mobile-checks each had **0 recorded job steps**. They do not establish executed tests; not releasable. Travis PR check was queued.
- Local build blocked: current tool environment cannot resolve GitHub from the container; connected Box machine previously refused work due empty wallet. Do not report tests as passing or a successful deployment.
- Verification must use an **isolated detached Git worktree** with a free-disk guard; do not switch the live production checkout or restart the running manager/backend.
- Safety constraints unchanged: SHADOW/SAFE_MODE/HALT; no broker execution, order mutation, bypassed protections, or unsanctioned release.

## SterlingHQ rebrand — 20 November 2026

```sterling-work-record
{
  "id": "pending:sterlinghq-rebrand-20261120",
  "status": "pending",
  "title": "SterlingHQ presentation and brand identity upgrade",
  "branch": "brand/sterlinghq-identity-20261120",
  "goal": "Rebrand visible product, PWA, mobile and notification surfaces while keeping historical runtime and trading interfaces compatible.",
  "scope": "React and static frontends, metadata, PWA/native display, notifications, user-facing backend labels, tests, docs.",
  "blocker": "Live authenticated Sterling KITE To-do and Ubuntu host are not accessible through the GitHub connector in this session.",
  "plan": [
    "Update only customer-facing brand labels and metadata.",
    "Retain API, session, storage, package, service and trading safety identifiers.",
    "Add brand regression and acceptance plan; submit draft PR."
  ],
  "verification": [
    "Sign-in Classic/New, navigation and Help/About visibly show SterlingHQ on phone and desktop.",
    "Installed PWA and native app display SterlingHQ without changed app/package identity.",
    "Run brand Node test, build, unit/E2E, bot/push test and exact serving SHA check before publication."
  ],
  "validation": [
    "GitHub source assertions in patch construction; no npm runtime tests or public deployment checks executed.",
    "Live To-do unavailable; durable source record requires reconciliation."
  ],
  "reconciliation": "Create/find corresponding real KITE To-do, save actual PR and commit/evidence, read back 12-character ID and replace pending reference."
}
```

```sterling-work-record
{
  "id": "pending:frontend-startup-readiness",
  "status": "pending",
  "title": "Release the frontend shell when required startup stages finish",
  "branch": "perf/frontend-startup-readiness",
  "goal": "Improve sign-in and workspace reload readiness",
  "scope": "Frontend startup requests, route loading, mobile targets, command palette, shared design tokens, and route regression verification",
  "blocker": "Configured KITE backend runtime and live tracker unavailable in the execution workspace.",
  "plan": [
    "Remove the global query quiet timer",
    "Verify explicit readiness gates and background fetch independence",
    "Continue the page and performance audit"
  ],
  "verification": [
    "Reload with a slow background query and check the shell becomes usable after authentication and required stages complete."
  ],
  "validation": [
    "Reconciled PR 754 with the current main navigation and login behavior. Fixed media export drift and mobile player startup without native-HLS helpers. Design budgets and targeted release regressions passed.",
    "Keyboard selection now scrolls the active KITE command into view. The regression failed before the fix and all five palette tests and the production build passed afterward.",
    "KITE symbol commands use the workspace chart handler. The command palette regression suite and production build passed.",
    "Command palette composition and dynamic selection coverage passed in the focused 11-test run. Production build passed.",
    "Verified SDL overlay initial focus reaches a body link after a hidden field. The focused regression failed before the fix and passed afterward.",
    "Reproduced incorrect opening focus for a selected radio group. The modal keyboard regression suite passes with selected-radio focus and bidirectional wrapping.",
    "Shared dialog container stacking regression reproduced and fixed. Three modal tests and the production build passed.",
    "When a parent dialog closes before its child, focus stays in the child and returns to the original workspace control on final close. The regression failed before the fix and passed afterward. The production frontend build passed.",
    "PR #754 modal keyboard follow-up: production build and focused regression passed. Six-width Chromium disclosure fixture verified forward/reverse wrapping and Escape restoration. GitHub did not provide runner steps and the connector rejected the check-annotations endpoint.",
    "PR #754 timestamp follow-up: production build passed. Existing and revised timestamp strings matched across a 1,000-value fixture and boundary cases. See frontend-performance-audit.md.",
    "PR #754 formatting follow-up: benchmark showed identical formatted labels. Chromium verified premium selector changes at all six widths using combobox roles. See frontend-performance-audit.md.",
    "PR #754 premium plots: first-quote and missing-price regression checks passed. Compared all 1,700 synthetic premium values to direct lookup. Benchmark and scope are documented in frontend-performance-audit.md.",
    "PR #754 research curve follow-up: 12 focused tests and production build passed. Compared every point in 10,000 seeded chains with direct enumeration. Isolated benchmark is in frontend-performance-audit.md.",
    "PR #754 open-interest payout follow-up: production build and five focused tests passed. Direct payout reference checked on 384 ordered examples and edge cases. Isolated timings recorded in frontend-performance-audit.md.",
    "PR #754 OI chart: production build and three focused tests passed. Two-expiry Chromium fixture verified keyboard activation and target size at all six widths.",
    "PR #754 loader follow-up: production build passed, 18 focused checks passed, and Chromium verified off/system startup media selection and disposal after readiness. See frontend-performance-audit.md.",
    "PR #754 runtime follow-up: prevent scroll timer churn, skip unnecessary theme probe mutations, reuse WebGL staging arrays. Seven focused tests passed; device frame-rate measurements remain open.",
    "Follow-up on PR #754: repeated ready notifications now skip already-ready stages. All five startup curtain tests and the production build passed. GitHub UI workflow attempt 2 ended with no runner and zero steps.",
    "PR #754, draft. Production build passed. Full local Vitest run passed 3,993 tests in 429 files. Six-width smoke check passed on ten route destinations with fixture data. Before/after timings and remaining coverage gaps are documented in docs/ai/frontend-performance-audit.md. Historical workflow runs on the PR failed before job steps. No deployment verified."
  ],
  "reconciliation": "Find or create the live KITE item, save branch and verification details, and read the item back."
}
```

## Arc integrated remediation — 25 November 2026

```sterling-work-record
{
  "id": "pending:arc-integrated-remediation-20261125",
  "status": "reconciled",
  "work_status": "in_progress",
  "title": "Arc candidate integration and execution evidence",
  "branch": "arc/integrated-regression-candidate-20261125",
  "goal": "Complete Arc implementation/evidence, copy Sterling to card storage with the original retained as backup, and deploy only through applicable maintenance gates.",
  "scope": "Sterling Arc consolidated draft PR #861, retaining integrated candidates #834\u2013#860 and subsequent remediation. 57/61 canonical records have individually mapped candidate evidence; four economics records and all formal acceptances remain open.",
  "blocker": "Card migration, storage, reconnected-broker inventory and rollback prerequisites resolved. Exact candidate host/operator acceptance is not performed (latest user instruction excludes candidate deployment); full physical-device, broker lifecycle/incident and authentic native/forward economics remain unverified.",
  "plan": [
    "Preserve original installation while operating same installed release and new backups on card; final backup restore proof in progress.",
    "Retain exact source/nodeid/hash receipts and the unchanged formal/strategy acceptance requirements.",
    "Await genuine forward/native premium, target-host/operator, physical-device and actual broker/incident evidence; never manufacture acceptance or enable trading."
  ],
  "verification": [
    "Verify PR #861 exact head and its committed pending tracking record.",
    "Run work-record validation, then full isolated backend, frontend, migration, build and integration gates; failures remain blockers."
  ],
  "validation": [
    "Focused exit contract: 60 passing after 13 passing and 47 failing against the prior module with broker doubles.",
    "Projection continuity: 3 passing after 1 passing and 2 failing with disposable SQLite and stubbed inventory.",
    "Five selected backtest tests passed against repo engine sources with synthetic fixtures. The original funded-chronology expectation was reproduced failing.",
    "Full regression, runtime account binding, migrations and economics are pending.",
    "Replay continuation passed 21 focused checks, 30 cases from the unified backtest file and 3 isolated HTTP contract checks. The first integrated commit is eadbc5d6adaaad1c7c476286edfbed2d2826f06f.",
    "Risk evidence 29/29, replay 37/37, unified backtest file 30/30, and miniature HTTP contracts 3/3 in isolation. Candidate CI reported failures without accessible steps or logs.",
    "Focused replay 45/45 and unified backtest file 30/30 passed in isolation after the CV-32/33 chronology correction.",
    "CV-37/38 passed 9/9 after 2/9 on the earlier engine. Focused replay 54/54 and unified replay file 30/30 passed in isolation.",
    "Focused replay 76/76, unified replay file 30/30 and five funding/chronology cases passed in isolation.",
    "At b35cded8: 180 commits and 147 modified files; candidate coverage 57/61, formal closure 0/61. All six Actions workflows failed. No current integrated pass evidence.",
    "26 November continuation: recovered remote PR #861 head 7bee1ef5, main b535eca9 and divergent integration branch 28bf3d44 (6 commits absent by ancestry, 148 candidate-only commits). Graph tools unavailable; source comparison fallback required. No production state accessed.",
    "26 November: reproduced and repaired conditional-config wrapper integration, consumed protective trigger cleanup, owner-bound virtual Gamma quote reads, effective Gamma labels and stale fixtures. 2018 scoped backend cases passed before final terminal/Gamma changes; 62 terminal/Gamma cases and 72 lifecycle/simulation cases passed after those changes (overlap; do not sum). 46 changed frontend cases and production build passed. Full frontend diagnostic: 4061 passed/34 failed; Gamma failures subsequently repaired. Full locked backend diagnostic still running.",
    "Source 89c8670e: all 868 backend test files assigned once across four isolated locked-Python groups: 14900 passed, 107 failed, 30 skipped. Exact full frontend: 4064 passed, 32 failed; the same 32 failed nodeids reproduce on frozen main b535eca9. Repaired strict-margin/MTM, registry revision, expiry/clock and tenant-protection fixture contracts and previous-stop failure detail; all original 107 failed backend nodeids now pass. Full resulting-source grouped rerun pending. Logs and hashes saved under docs/qa/2026-11-26/arc-verification-89c8670e.",
    "Final b7eeed2c grouped verification: 15006 passed, one stale release-hardening cache-injection test failed, 30 skipped. Three groups passed completely. Correct the remaining fixture to use positions.register and rerun its whole module and affected group; retain old failure logs. Production code is unchanged by this final fixture correction.",
    "Final selected backend groups: 15007 passed, 30 skipped across all 868 files; group 0 passed at 84c84017 after the final fixture correction, unchanged groups 1\u20133 passed at b7eeed2c. Preserved remote CSP commit 473162cc; backend tree unchanged. Full frontend at 473162cc: 4065 passed/31 failed, no candidate-only failure versus main; current build passed. Static gateway 6 passed, release compatibility 100 passed. Logs/hashes and exact source boundaries saved in arc-verification-final. Formal 0/61, economic 0/4; no qualifying receipts created.",
    "Live tracker f4b6a29494f7 created on the configured host; user authorizes development deployment, waiving CI/CD and independent review only.",
    "26 November host checks: backend da354780 healthy, frontend-only compatibility refused SOURCE_OR_CONTRACT_CHANGED_backend; existing rollback 2026-11-25 restore FAILED three checksum checks. Local exposure 0 positions/0 unresolved intents; live broker UNKNOWN due missing/expired token. Existing SAFE_MODE and initialized global HALTED preserved. Publisher exited 2 below 2 GiB reserve. Browser Chromium 18 passed; current production build passed.",
    "Final full frontend source: 4096 passed in 445 files, zero failures; build/typecheck passed; 18 Chromium browser cases passed; exact-value stylesheet equivalence passed and design budgets unchanged. Full logs/hashes in arc-deployment-readiness. Host refusal is genuine external recovery work; not deployed.",
    "Follow-up: reproduced 4 terminal-mark/economic-scoring failures and rapid-click duplicate request. Repaired terminal open-position accounting and synchronous request dedup; full current worktree backend 15011 passed/30 skipped over all 868 files in four groups, frontend 4098 passed/445 files, build/typecheck passed, Chromium18 and WebKit18 passed. New storage bootstrap security8 passed, real card SQLite concurrent/crash and lock/unlock/remount checks passed. User reconnected Kite; host local/broker exposure0, SAFE_MODE+HALTED preserved. Fresh rollback restore PASSED3184885 rows/2 databases, maintenance_restart_allowedtrue. Card copy in progress; no service switch or updated-source deployment yet.",
    "Card same-version migration verified with all four services and actual DB/Python on encrypted volume; original installation/local TV edit retained. Stopped DB copies matched SHA256/integrity,5428tracked files matched; authenticated PCR Desk reload and public/local health passed. Actual wrong-volume systemd start refused. Both Dockerfiles at933dc59b built and runtime smoke passed; backend productionauth401 and clean shutdown with loopback-only/no realcredentials; nginx served exact index/build bytes. Seven exact source software criterion receipts and seven CAGR boundary checks saved; full formal0/61, economics0/4 INCONCLUSIVE freshly reconciled. CI/review waived; no candidate merge/deploy/live activation."
  ],
  "reconciliation": "Reconciled: created and read back live KITE To-do f4b6a29494f7 on the actual configured host. Continue saving this task and PR #861; preserve pending-reference history.",
  "pr_url": "https://github.com/nageshmadaram/sterling/pull/861",
  "commits": [
    "89c8670e77f79751d3de1398b284c5ee943f4346",
    "b7eeed2c6476ee417a52da29d15d12a2251afaca",
    "84c84017a72b9a69a787d51f34aeed1848be56f7",
    "473162cc724507401467f100a56192da1a58eb3b"
  ],
  "todo_id": "f4b6a29494f7"
}
```


## Isolated observation verification — 26 November 2026

```sterling-work-record
{
  "id": "pending:arc-isolated-observation-verification-20261126",
  "status": "pending",
  "title": "Independently verify replay observation chronology at PR 861",
  "branch": "arc/integrated-regression-candidate-20261125",
  "goal": "Run contained exact-source observation tests and repair reproduced chronology defects.",
  "scope": "Generic research replay validation and disposable regression fixtures; draft PR #861 only.",
  "blocker": "Current user prohibits production storage access; live To-do f4b6a29494f7 cannot be updated without accessing its production database. Cloud workspace is not included in free plan and will not be woken.",
  "plan": [
    "Recover remote source and canonical registers.",
    "Run network-isolated tests with synthetic fixtures and temporary state.",
    "Repair only reproduced source gaps; publish with expected-head protection and verify readback."
  ],
  "verification": [
    "1. Inspect PR #861 source SHA and attached test log hashes.",
    "2. Run observation fixtures with isolated temporary state; overlapping observation windows must refuse."
  ],
  "validation": [
    "Recovered remote head 1ae03bf5d251bfd3b3a2127182a8b51779496e17. Actual Python3.14 isolated tests: before18passed/2failed, after123passed, final253passed in9modules. Logs/source hashes committed in arc-overlap-verification. Formal0/61, economics0/4 unchanged. PR861 draft; no merge/deployment. Counts overlap; historical locked3.12 results not rerun.",
    "Existing local checkout is active in another run; independent shared-object clone created without changing that checkout. No production storage, broker, service or safety access."
  ],
  "reconciliation": "When production tracker access is explicitly authorized, update existing f4b6a29494f7 with these results and read back. Preserve this deferred record."
}
```

## Arc breaker durable read-back — 27 November 2026

```sterling-work-record
{
  "id": "pending:arc-breaker-durable-readback-20261127",
  "status": "pending",
  "title": "Arc drawdown breaker durable read-back",
  "branch": "fix/arc-breaker-durable-readback-20261127",
  "goal": "Prevent new entry admission when persistence of drawdown safety state cannot be verified.",
  "scope": "SuperTrend breaker read-back, concurrency-safe conditional writes, process-local locking and missing-state diagnostics; isolated component checks. No production or broker changes.",
  "blocker": "Authenticated Sterling tracker and exact application execution environment are unavailable; GitHub jobs have no recorded steps.",
  "plan": [
    "Verify exact persisted payload before admitting new exposure.",
    "Exercise initial, peak and HALT storage failures and normal restart paths.",
    "Run full application acceptance before closure.",
    "Prevent competing stale writers from overwriting a new peak or HALT using SQLite exact-value conditional update."
  ],
  "verification": [
    "Inspect immutable before/after receipt and regression cases.",
    "Execute locked application suite and verify protective exit continuity.",
    "Reconcile the actual live To-do when authorized host access is available."
  ],
  "validation": [
    "Isolated probe: before 3/8, after 8/8; actual risk class, matched source fragments and temporary SQLite adapter.",
    "Five new full application parameter cases authored, not executed.",
    "CI log retrieval returned BlobNotFound; no release certification.",
    "Latest actual isolated probe: 13/13 checks, including two independent-process races; component scope only. Four additional application parameter cases authored, not executed."
  ],
  "reconciliation": "Find or create matching Arc To-do on authenticated host, save the evidence and actual status, read back genuine ID and update this record without inventing a tracker receipt."
}
```

Todo ID: pending:arc-breaker-durable-readback-20261127
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
User summary: Require verified, concurrency-safe persisted drawdown state before admitting new SuperTrend exposure.
User detail: Missing, stale or unreadable read-back refuses new entries and invokes the existing storage fault halt path.
User detail: SQLite compare-and-set rejects a stale concurrent writer; process-local assessment/reset serialized, missing warm record reported unknown.
User detail: Latest isolated write-boundary checks 13/13 passed, including two independent-process races; application regression suite not executed.
Why it matters: Lost or overwritten safety state must not silently grant exposure after a storage failure or worker race.
Verification: 1. Inspect pinned write-boundary evidence and source. 2. Run backend/tests/services/test_kite_engine_risk_persistence.py in an isolated locked checkout. 3. Verify actual durable halt and protective exits, plus full cross-process admission, without live orders.
Validation: Executed 13/13 isolated component cases using source-matched functions and temporary SQLite. Fixture adapter and breaker object; no app-wide certification. Earlier separate 8-case receipt retained.
Delivery status: Draft PR #867; no production changes. Issue #383 remains open pending integrated acceptance.

Evidence: [concurrent persistence checks](https://github.com/nageshmadaram/sterling/blob/0a2c53427b6017355f888f068e92a9c286ade499/docs/qa/2026-11-27/arc-breaker-concurrency-verification.md); [earlier read-back probe](https://github.com/nageshmadaram/sterling/blob/8aed4f40088d1a7c208e041895908bf182b2822f/docs/qa/2026-11-27/arc-breaker-readback-verification.md).

## Snapback replay integrity — 27 November 2026

```sterling-work-record
{
  "id": "pending:snapback-replay-evidence-integrity-20261127",
  "status": "pending",
  "title": "Snapback research replay evidence integrity and economic admission",
  "branch": "fix/snapback-replay-evidence-integrity-20261127",
  "goal": "Prevent invented fills, invalid execution economics and falsely completed research exposure.",
  "scope": "Historical replay, causal quotes, risk and fees, finite target/capital checks; isolated planning component verification only.",
  "blocker": "Authenticated live tracker and full locked application runtime are unavailable.",
  "plan": [
    "Validate historical input, contract identity, causal quote and risk constraints.",
    "Separate unresolved positions from completed trades and use shared venue costs.",
    "Reject nonfinite cash, day-loss budget and feasibility ceiling.",
    "Execute full application verification and reconcile actual research evidence."
  ],
  "verification": [
    "Inspect candidate PR and immutable component receipt.",
    "Run the Snapback economics, feature and causal replay test modules in an isolated locked checkout.",
    "Compare native premium replay against frozen authenticated data before economic promotion."
  ],
  "validation": [
    "Executed isolated planning source probe 10/17 before and 17/17 after; verified remote fragment identity.",
    "Nine new full application parameter cases authored, not executed.",
    "Earlier PR changes remain unverified at integrated scope; no live orders or deployment."
  ],
  "reconciliation": "Find or create matching Arc To-do when authenticated tracker becomes available, save exact evidence and read back genuine ID."
}
```

Todo ID: pending:snapback-replay-evidence-integrity-20261127
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
User summary: Harden Snapback historical replay, economic calculations and capital admission.
User detail: Refuse invalid quote identity, uncertain fills and unresolved exposure presented as completed research.
User detail: Reject nonfinite cash, loss budget and target ceiling; isolated planning probe improved from 10/17 to 17/17.
Why it matters: Modelled results must not admit unfunded trades or misstate evidence.
Verification: 1. Inspect source and committed component receipt. 2. Run Snapback economics, features and causal replay test modules. 3. Verify frozen native-premium and forward evidence separately.
Validation: 17/17 isolated planning checks passed after the fix with fixture adapters; nine full application parameter cases authored, not run. Other candidate changes require integrated testing.
Delivery status: Draft PR #868; no production changes, formal dossier closure or economic acceptance.

[Finite-risk verification](https://github.com/nageshmadaram/sterling/blob/d408a325c2d781c3b7ed1e3b0f049f97543902bc/docs/qa/2026-11-27/snapback-nonfinite-risk-inputs.md)

## Original research candidate scope

Research-only Snapback candidate based on e9267fcd. Strict contract identity and causal bid/ask/depth checks; no invented fills; unresolved exposure preserved; effective target rounded upward; contiguous same-date OHLC warmup and previous-band alignment. Shared order-charge model, NFO/BFO, dated STT, itemized charges. Continuation adds regular-session admission, configured entry window, min(configured, canonical) daily caps, cooldown, session-opening risk basis, frozen canonical horizon and grid-safe square-off boundary, explicit missed-boundary unresolved state, config hash, trade observation timestamps, no broker stop assumed, and no premium runner promotion from underlying bars. Target ceiling must be explicitly assumed or is UNMEASURED. Coarse intervals incapable of 30-bar same-session warmup are reported unsupported rather than completed quiet experiments. Preserves one-lot restriction. Legacy standalone fee estimator retained; other historical fee changes, precise observed bar availability, premium continuation data, broker contract-note reconciliation, and actual economic acceptance remain open. All new regression cases unexecuted; draft pending exact-head validation. No live permissions or production changes.

## Arc six-workstream integration — 27 November 2026

```sterling-work-record
{
  "id": "pending:arc-six-workstreams-20261127",
  "status": "pending",
  "title": "Consolidate six Arc remediation workstreams at immutable source heads",
  "branch": "integration/arc-six-workstreams-20261127",
  "goal": "Create a single isolated integration candidate retaining every changed source file, test and evidence record.",
  "scope": "Six draft PRs 867–872; no production, broker or safety control changes.",
  "blocker": "Authenticated live tracker unavailable; GitHub Actions jobs fail before reporting steps; dedicated execution machine refused startup because its credit wallet is empty.",
  "plan": [
    "Combine unique source blobs from the six pinned PR heads.",
    "Preserve both additive tracking records and verify the complete changed-path inventory.",
    "Run exact-source integrated regression and reconcile subsequently advanced branches."
  ],
  "verification": [
    "Compare consolidated tree to pinned base; every non-overlap blob must match its source head.",
    "Verify both source tracking IDs and consolidation record are present once.",
    "Run locked application regression, concurrency, protective exit and research validation before release."
  ],
  "validation": [
    "GitHub compare identified 45 unique changed paths, including one append-only documentation overlap.",
    "Integration candidate is source-only; no new runtime tests or production certification.",
    "Integrated Gamma nonnumeric volume repair at source 531ce260: 22/22 isolated source-fragment checks passed (14/22 before), 21 full application cases authored, not run. Candidate path inventory 50/50 and 48 source blobs verified incrementally.",
    "Integrated drawdown unchanged-assessment and failed RESET persistence retry at source 2d7c30a0: actual isolated extracted-function checks 9/9 after versus 4/9 before, four application cases authored not run; 51 expected paths and 49 non-overlapping source blobs verified incrementally.",
    "Consolidated two further source fixes directly in integration; actual isolated checks 20/20 after versus 7/20 before. Four changed source/test blobs are explicit integration overrides, 15 application cases authored not run. Offline runner bash syntax passed; runtime not executed.",
    "Read eight complete Git trees: previous candidate 53/53 expected diff, no wrong source/override blob or mode; hardened offline QA runner actual Bash syntax and 8/8 preflight/stub orchestration checks, no real integrated tests. All 11 issue gate dependencies documented; current local container cannot resolve GitHub."
  ],
  "reconciliation": "When authenticated tracker is available, find or create matching task and save exact source heads and validation evidence; read back genuine ID."
}
```

Todo ID: pending:arc-six-workstreams-20261127
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
User summary: Consolidate six Arc safety, strategy research and attribution workstreams without losing source evidence.
User detail: Preserve exact source blobs and both pending tracking records; all six source PR heads pinned.
Why it matters: Individual mergeability is not combined application compatibility.
Verification: 1. Compare integrated tree to pinned base and source heads. 2. Verify unique tracking records. 3. Execute locked integrated regression and target-host acceptance.
Validation: Source-level consolidation only; no new application test execution or economic acceptance.
Delivery status: Isolated integration candidate; source PRs retained, no main merge or deployment.

## Arc header and Apex consolidated repair — 28 November 2026

```sterling-work-record
{
  "id": "pending:arc-header-apex-repair-20261128",
  "status": "pending",
  "title": "Repair workspace header and Apex paper signal diagnostics",
  "branch": "fix/mobile-header-apex-access-20261128",
  "goal": "One left-hand navigation control, visible workspace identity separator, and truthful account-scoped Apex paper telemetry without relaxing safety.",
  "scope": "PR #894: Classic and Stellar-family headers, Apex authenticated status/report, worker lifecycle, evidence journal, account cache and focused tests.",
  "blocker": "Live Sterling To-do runtime and authenticated production session unavailable; connected cloud machine startup refused because credit wallet is empty; isolated container cannot resolve github.com. GitHub jobs report failures and selected job logs return BlobNotFound.",
  "plan": [
    "Keep all source repairs in PR #894 and preserve existing administrator and paper-only permissions.",
    "Correct header geometry, account/run isolation, read-only report handling, lifecycle races and diagnostic states.",
    "Validate exact-head backend/frontend suites and browser geometry before merging; verify authenticated target-host Apex data without starting a worker."
  ],
  "verification": [
    "On a verified candidate build, open Arc at phone and desktop widths; exactly one navigation trigger must be left of SterlingHQ, with a divider before Arc.",
    "Open Echo, Space and Administration where granted; check workspace label, divider, chooser and navigation remain usable.",
    "Open Apex as designated administrator; verify status, active account, current run and historical evidence; distinguish missing journal, zero signals and market closure.",
    "Use a permitted non-administrator fixture; verify 403, no report data and no unauthorized execution controls.",
    "Run targeted regressions, then production safety and compatibility gates; verify release notes only after authorized publication."
  ],
  "validation": [
    "GitHub source publication verified; source changes through 9b4507c76aa2e13f19fa9c990954484e776aab7c committed to existing draft PR #894.",
    "Executed isolated source-fragment Python checks: normal startup returns run; cancelled startup waits for creation and finalizes abandoned run FAILED. Both passed.",
    "Executed isolated SQLite checks: timestamp query selects only the requested run and excludes non-signal/missing-frame events; empty history is null; read-only mode rejects writes. Both checks passed.",
    "Full repository tests, TypeScript build, device acceptance, actual Apex worker/feed state, historical production signal count and deployment are not verified. CI failed; cause of failures not established."
  ],
  "reconciliation": "When live tracker access returns, find or create matching Sterling Arc To-do, save this record with PR #894 and exact verified head, read back real ID, and mark reconciled only with confirmed saved ID."
}
```

Todo ID: pending:arc-header-apex-repair-20261128
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
User summary: Restore a consistent left navigation and workspace divider, and make Apex show verified paper-signal history or an explicit reason why data is unavailable.
User detail: Keep one header navigation trigger and consistent SterlingHQ/workspace identity across shared Classic and Stellar-family shells.
User detail: Distinguish authorization, market closure, broker readiness, missing history, worker transitions and reconciliation blockers.
User detail: Isolate cached data by account and run, use read-only historical evidence, and safely finalize cancelled startup attempts.
User detail: Keep administrator-only authorization, paper execution, risk fences and existing branch protections intact.
Why it matters: Empty telemetry must not be interpreted as zero signals, and stale data must not be mistaken for the current account or run.
Verification: 1. On the verified candidate, inspect Arc and other granted workspaces on phone and desktop. 2. Check one left navigation trigger and separator. 3. Inspect Apex as admin and non-admin; verify explicit history, readiness and access states. 4. Run regression and safety gates before release.
Validation: Isolated startup-cancellation and SQLite checks passed in a local harness; source publication verified. Full application tests and physical-device/production acceptance not run. Earlier CI failed; logs unavailable.
Delivery status: Source committed to draft PR #894; not merged or deployed; live tracking and authenticated runtime verification unavailable.


```sterling-work-record
{
  "id": "pending:atlas-intro-reconciliation-20261128",
  "status": "pending",
  "title": "Restore compact globe Explore without duplicated introduction",
  "branch": "fix/atlas-intro-reconciliation-20261128",
  "goal": "Remove the obstructive retired Discover worldwide card in Space and Echo and preserve current map navigation.",
  "scope": "Canonical discovery JS/CSS, TV and Radio standalone copies, and targeted unit/browser regressions.",
  "blocker": "Live Sterling To-do runtime unavailable; connected execution machine previously refused startup because credits were exhausted.",
  "plan": [
    "Reconcile the exact previously fixed discovery source from b3c27397080ef56323277be1f81c1c594a529a2c into main without reverting newer TV viewport CSS.",
    "Synchronize the embedded discovery sections in both standalone exports and restore prior regression assertions.",
    "Verify source parity and publish an isolated frontend-only candidate."
  ],
  "verification": [
    "Open Space > Explore on a phone; the globe is unobstructed and the Search map button remains available.",
    "Select and close a country, search and dismiss, then return to Explore; the retired introduction never reappears. Repeat in Echo and on desktop."
  ],
  "validation": [
    "Compared production 22cf3f258adad03c9227669b00e9194d0a4ed3cc against earlier b3c27397080ef56323277be1f81c1c594a529a2c; divergent history confirmed and only six discovery JS lines differed, all related to the missing fix.",
    "Focused assertions restored and extended; browser/application tests not executed in this session."
  ],
  "reconciliation": "Find or create the live Sterling To-do, record the PR and exact release identity, save and read back real ID, and mark reconciled only after successful save."
}
```

Todo ID: pending:atlas-intro-reconciliation-20261128
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
User summary: Restore the uncluttered Space and Echo Explore maps; remove the previously retired Discover worldwide card.
User detail: Reconcile the earlier branch fix into current main rather than hide the card with responsive CSS.
User detail: Keep map search, layers, zoom, country results and the latest Space viewport navigation.
User detail: Restore correct TV channel and Radio station terminology and guard against the card returning after selection or refresh.
Why it matters: The prior branch-only fix was lost during main-based publication; retaining it in canonical source prevents the same branch reconciliation failure.
Verification: 1. Open Space > Explore on a phone and confirm no Discover worldwide card. 2. Use search and select then close a country. 3. Repeat in Echo and desktop. 4. Verify exact release identity and map assets after publication.
Validation: Prior and current source compared; targeted source assertions and test coverage added; full browser/application execution not performed.
Delivery status: Isolated source repair candidate; not yet merged or deployed. Live To-do unavailable.

## Dormant project removal — 29 November 2026

```sterling-work-record
{
  "id": "pending:sterling-dormant-v2-removal-20261129",
  "status": "pending",
  "title": "Remove dormant V2 integration from active Sterling",
  "branch": "work/platform",
  "goal": "Restrict the release tracker and active stores to Sterling only while preserving recovery of the separate project.",
  "scope": "Web/mobile stores, preferences, release evidence adapters, simulation formatter, branch governance, Telegram UI regressions and scoped pane refresh cancellation.; ARC durable worker cancellation and EMA replay; strict credential-store inspection and live broker fingerprint regression.",
  "blocker": "Full CI execution and production deployment are not yet verified.",
  "plan": [
    "Preserve exact historical source refs in dormant repository archive.",
    "Remove the second repository from live UI and backend allowlists.",
    "Remove unused legacy flags and signal formatter; retain shared safeguards.",
    "Run targeted and integrated regressions before publication.",
    "Reconcile platform governance, Telegram diagnostics coverage, and pane touch cancellation into the existing platform candidate.",
    "Combine exact ARC candidate source blobs and preserve its independent tracking records before integrated validation.",
    "Combine exact security candidate source blobs and preserve independent security work record. Validate all three former lanes on the same immutable head."
  ],
  "verification": [
    "Archive manifest includes 22 exact source tips; ten draft PRs closed without merge.",
    "Canonical source searches identified the active release-tracker integration and stale preference switches."
  ],
  "validation": [
    "Source changes and regression tests staged; full test execution pending.",
    "Governance, Telegram diagnostic and pane refresh fixes are committed; current test execution remains pending.",
    "Latest sampled GitHub frontend job has no executed steps; failure cause is not verified. Full repository regression is pending.",
    "ARC and platform candidates share only the append-only work-record document; both source sets preserved in a candidate merge.",
    "Security and combined ARC/platform share only the append-only work-record document. Exact candidate source blobs retained; full tests remain pending."
  ],
  "reconciliation": "Attach actual test evidence and deployment receipt to the tracking record before release."
}
```

## Historical ARC reconciliation — 29 November 2026

```sterling-work-record
{
  "id": "pending:historical-arc-reconciliation-20261129",
  "status": "pending",
  "title": "Historical ARC reconciliation and baseline regression",
  "branch": "work/arc",
  "goal": "Validate current canonical source against historical strategy safety intent without overwriting later safeguards.",
  "scope": "Static source reconciliation evidence and isolated baseline regression of unchanged application source; no production deployment or broker access.",
  "blocker": "Authenticated Sterling tracking service and local runtime are not available through the GitHub integration.",
  "plan": [
    "Review source on canonical main and six historical strategy tips.",
    "Run existing GitHub Actions test gates on the documentation-only ARC branch.",
    "Keep divergent references until regression and operational retirement checks are satisfied."
  ],
  "verification": [
    "All 51 compared file instances exist in canonical main; 30 blob matches and 21 differences.",
    "Static inspection found later safeguards in six strategy areas.",
    "Both canonical main commits remain unchanged."
  ],
  "validation": [
    "Static source inspection complete; integrated regression not yet passed.",
    "Existing tests must execute on isolated CI runners; no live broker credentials."
  ],
  "reconciliation": "Create or reconcile the actual Sterling tracker record when authenticated tracker access is authorized; attach CI evidence and final dispositions."
}
```

## Repeated cancellation safety — 29 November 2026

```sterling-work-record
{
  "id": "pending:arc-repeated-cancellation-20261129",
  "status": "pending",
  "title": "Preserve blocking work across repeated cancellation",
  "branch": "work/arc",
  "goal": "Prevent repeated cancellation from prematurely releasing durable transaction waiters or EMA replay capacity.",
  "scope": "Shared async blocking helper and EMA replay cancellation cleanup; synthetic tests; no deployment or trading changes.",
  "blocker": "GitHub Actions jobs previously failed before runner steps; local application environment unavailable to this integration.",
  "plan": [
    "Shield worker during repeated cancellation.",
    "Preserve cancellation outcome after worker settles.",
    "Exercise success, worker error and repeated cancellation paths."
  ],
  "verification": [
    "Static source inspection identified unshielded gather and second-cancellation escape.",
    "Source and regression tests prepared on work/arc."
  ],
  "validation": [
    "Full repository tests and CI remain required; no claim of production acceptance."
  ],
  "reconciliation": "Reconcile this deferred record against the actual Sterling tracker and attach exact test results before merge."
}
```

## Strict credential inspection — 29 November 2026

```sterling-work-record
{
  "id": "pending:security-strict-config-inspection-20261129",
  "status": "pending",
  "title": "Fail closed on unreadable credential configuration",
  "branch": "work/security",
  "goal": "Prevent startup and live-broker security validation from treating a failed configuration enumeration as an empty registry.",
  "scope": "Strict configuration inspection; real SQLite read denial; production and live posture tests; historical Telegram fingerprint regression. No deployment, trading or V2 changes.",
  "blocker": "Private repository GitHub Actions has failed before recording any job steps; authenticated Sterling tracker and local full application test environment unavailable.",
  "plan": [
    "Use the existing strict configuration enumerator.",
    "Inject SQLite authorizer read denial in a disposable test database.",
    "Verify recovered access still rejects plaintext credentials and accepts valid encrypted credentials.",
    "Reconcile the historical live-broker fingerprint test with the new strict inspection regression."
  ],
  "verification": [
    "Canonical source uses get_all_configs, which catches database failures and returns an empty mapping.",
    "Existing get_all_configs_strict propagates an explicit storage error."
  ],
  "validation": [
    "Regression coverage added; execution in full repository remains pending.",
    "Restored the historical live-broker fingerprint regression in 5a73253d4ec6ad945cd10410bfafe7f7e28c7819; its actual test execution is pending.",
    "Latest sampled GitHub frontend job has no executed steps; failure cause is not verified. Full repository regression is pending."
  ],
  "reconciliation": "Reconcile the pending record in the Sterling tracker and attach exact-SHA test receipts before merge."
}
```


## VECTOR — 3 December 2026

```sterling-work-record
{
  "id": "pending:vector-signal-research-20261203",
  "status": "pending",
  "title": "VECTOR source-faithful buyer-side signals",
  "branch": "feature/vector-signal-research-20261203",
  "goal": "Provide real-time CE/PE entry and sell-to-close signal cards for equity and index options, preserving all documented setup rules.",
  "scope": "VECTOR source gates, measured stock/index setup routing and context composition, automatic bar-based management, scoped journal, account-bound worker, approval-gated signal projection and existing APEX card presentation. Publication code is wired; no approved production runtime is active.",
  "blocker": "Live To-do, code-review-graph and production host unavailable; cloud execution wallet empty. Verified upstream breadth-volume, sector and actual event providers, approved research thresholds, trusted startup/session provisioning, full QA/build/replay and release approval remain outstanding. BTST/PEAD exact rules absent from supplied material.",
  "plan": [
    "Implement explicit source gates and fail-closed rule contracts.",
    "Integrate causal market data and validated option selection.",
    "Reuse Apex presentation without altering Apex logic.",
    "Validate source fixtures, index adaptation and paper/replay before publication."
  ],
  "verification": [
    "Check source traceability and rule-specific rejection reasons.",
    "Verify both stock and index data with actual provider observations.",
    "Verify BUY CE/PE and SELL TO CLOSE lifecycle and account isolation.",
    "Verify existing Apex behavior remains unchanged.",
    "Run exact-commit scripts/verify_vector_candidate.sh on the isolated host staging directory; verify VECTOR research history and account isolation before any publication approval."
  ],
  "validation": [
    "Read repository README, AGENTS, Apex signal service, engine and board via GitHub.",
    "Source specification committed at 2ec09d69e274d61983d36c6c368d20a8fd14a3e3. No host tests, live data or deployment verified.",
    "2026-12-04: isolated exact-blob discovery, Kite identity resolver, SQLite journal and history projection tests passed 8/8 with synthetic broker inputs and fixture dependencies. Full regression and runtime not run.",
    "2026-12-04: isolated publication tests 12/12 passed in 0.09s with synthetic quotes and real SQLite transactions; exact publication blob a50cfed1e3fc97421aa395d2f4ab1dd6c750c9a3, journal 45bc41d8f7b8f4a3c2c6357f17f1f5431005cbc5, history_view cdfdbb76bbac3869d99fe904d533940e330bcc3c. Fixture dependencies for package helpers and clock; not a full repository test. Candidate QA script now includes frontend build, not executed on host."
  ],
  "reconciliation": "Create or update matching Arc To-do when runtime accessible, read back saved real ID and reconcile this pending record."
}
```


## StepUp Next Unified original integration — 11 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-original-integration-20261211",
  "status": "pending",
  "title": "StepUp Next original generator and dynamic contextual qualification",
  "branch": "engineering/dynamic-instrument-universe-20261211",
  "goal": "Reconcile the latest ZIP handover's original signal behavior with the dynamic Unified and Sectoral implementation.",
  "scope": "Dynamic original ticker adapter, authenticated read-only scanner, qualification caps, research separation, original-ticker capture/replay, independent comparison lanes, source-specific coverage, and atomic account universe configuration.",
  "blocker": "Local root storage reported 99% full, 1.9 GiB free; candidate prepared in existing verification worktree but deployment not performed. Authenticated runtime and real market coverage remain unverified.",
  "plan": [
    "Preserve original signal mathematics and dynamically classify broker candidates.",
    "Integrate original ticker watches into independent context qualification and show Unified/Sectoral in the default Signals view.",
    "Retain experimental research and add source-separated original capture/replay with identical settings across policies.",
    "Verify exact-commit source and runtime, then collect genuine market observations only."
  ],
  "verification": [
    "Open StepUp Next Signals in a real connected account before the regular session; check Unified top five, Sectoral top two per sector, and original underlying levels.",
    "Open Research tools to verify experimental scanner and research results are separate.",
    "Run exact-commit source verification in an isolated worktree; inspect account/identity, quote timestamps, ticker coverage, and option previews without authorizing live orders."
  ],
  "validation": [
    "Original checkpoint 9de9278a CI run 48806524357 verified successful.",
    "New integration source committed through 0014224d7519c5c8ecf83c07f4ebe99d0108dcef; four non-market structural checks added. Earlier iteration CI parse step passed but run 48814014184 was cancelled by newer pushes. Current exact-head CI completion not verified.",
    "No synthetic market prices, historical reconciliation, market replay, local runtime acceptance, deployment, or live execution performed.",
    "Exact release 52a1e9e7328c0da98f96ad256b6e2b5cb6d0b57f: GitHub CI 48824666815 completed successfully; operator fetched exact revision and reused existing detached verification worktree. Existing backend/web active, health HTTP 200 on existing main, not evidence of candidate runtime.",
    "Operator removed two clean detached worktrees retaining commit references; root free space unchanged. No backup or market data deletion authorized.",
    "Pre-open bounded recovery and logical SQLite snapshot sizing implemented in 8353c9ac8c36bc54a82d0841a39a010d400f4f93; four storage/control-plane tests added. New exact-head CI pending. No capture activation, merge, deployment or market tuning."
  ],
  "reconciliation": "Create or update the Sterling To-do item when local runtime access is restored; attach exact-head CI and operator verification evidence."
}
```


## StepUp classification import reliability — 12 December 2026

- Branch: `fix/stepup-classification-import-20261212`. Operator reported repeated browser JSON parse failures during manual paste; exact failed textarea bytes unavailable.
- Implemented direct UTF-8 JSON file selection, drag/drop, parsed row count, explicit save, paste fallback, and restricted public HTTPS raw GitHub/Gist JSON URL preview. No arbitrary network fetches, redirects, credentials, automatic save or live execution changes. Existing account-scoped validation retained. URL transport regression checks added.
- Live Arc tracker unavailable; reconcile this pending entry after authenticated access. Publication/runtime and authenticated import verification must be reported separately; no market performance assertion.


## StepUp qualification visibility and historical audit — 12 December 2026

- Todo ID: pending:stepup-qualification-audit-20261212. Live tracker inaccessible from repository connector; reconcile through authenticated Sterling runtime.
- Branch: `feature/stepup-qualification-audit-20261212`.
- Scope: all original context-qualified watches displayed in existing risk/reward and momentum rank order; Unified first five highlighted, Sectoral first two per sector highlighted. Existing capped selection lanes for option preview and research remain unchanged. No order or strategy-threshold changes.
- Added a collapsed per-candidate stage audit (Core, 1–6, missing evidence), a qualified-row inclusion toggle, provisional versus qualified ranks, symbol and stage filters, and best observed daily gate progress with original timestamps. Qualified historical observations retain the rank and highlight at observation; no retrospective ranking or fabricated missing observations. Unresolved selected economic identities are visible as unavailable.
- Increased new observed-history retention to 90 calendar days, bounded at 4 MiB/day and 4096 qualified observations plus at most 3000 audited listings subject to the byte cap. A 2 GiB free-space reserve and the configured Sterling-card mount/path check apply. The older ticker tape remains separately bounded. Existing historical files may have already expired or lack audit/rank evidence.
- Regression definitions cover every gate, ranking, no-qualified-observation session recording, isolation, and collapsed/filtered audit rendering. Exact candidate verification and authenticated runtime publication not yet established. No capture scheduler changes, no live execution changes, no profitability claims.

## StepUp paper entry rejection evidence — 2026-12-13

```sterling-work-record
{
  "id": "pending:stepup-entry-rejection-evidence-20261213",
  "status": "pending",
  "title": "StepUp paper entry rejection evidence",
  "branch": "fix/stepup-entry-rejection-evidence-20261213",
  "goal": "Explain qualified candidate rejections and observed net premium excursions without changing trade decisions.",
  "scope": "Research paper lifecycle, multi-session comparison and independent opt-in premium entry, trailing and original target extension sensitivity; no UI, order or live changes.",
  "blocker": "No authenticated local KITE tracker/runtime access through the GitHub connector.",
  "plan": [
    "Record bounded per-side candidate-frame rejection counts.",
    "Aggregate counts across matched complete replays without treating older missing counters as zero.",
    "Record sampled executable bid net extrema, giveback and entry/exit latency for closed paper trades; retain missing observation counts.",
    "Implement an explicitly configured premium momentum and extension challenger using the same observed quote tape; keep default behavior unchanged.",
    "Implement an independent explicitly configured sampled premium variation trailing guard; preserve initial risk, monotonic stops and original underlying exits.",
    "Add a one-time original target extension challenger gated by post-target executable bid, momentum, profit floor and time cap.",
    "Add isolated-overlay matched paper opportunity attribution and deduplicated rejection evidence; separate unresolved positions and unknown untraded outcomes.",
    "Harden full non-overlay setting equality and report capture gaps/classification availability; enroll candidate in existing focused source workflow."
  ],
  "verification": [
    "Run a new authorized original-source paper capture and exact replay at this revision; inspect policies.*.entry_rejection_observations_by_side.",
    "Compare matched captures and inspect the same field; counts are candidate-frame observations, not unique missed trades.",
    "Inspect observed_excursions and per-trade extrema, latency, and missing marks; compare by side and exit reason. No market fixtures or interpolated prices.",
    "Freeze six explicit premium filter settings, use sensitivity replay on the pinned baseline capture, and inspect separate CE/PE premium rejection counters and costed net results.",
    "Run a separate sensitivity replay changing only premium_trailing; inspect stop evidence, sampled excursions, giveback, net returns and drawdown without promoting the challenger.",
    "Run original-source sensitivity changing only target_extension; inspect TARGET_EXTENDED and TARGET_EXTENSION_REJECTED events, closed-trade evidence, unresolved positions, opportunity cost and net drawdown.",
    "Inspect matched_opportunity_analysis per lane and verify closed-net decomposition, unknown untraded outcomes and explicit coverage limitations."
  ],
  "validation": [
    "Source inspected and exact replacements checked. Added configuration and attribution-isolation invariant tests and enrolled branch in focused source workflow; execution results not yet observed. Real capture, replay and host verification not run."
  ],
  "reconciliation": "Find or create the KITE task, save branch/PR and verification status, read it back and reconcile this pending record."
}
```

## Reconcile pending GTI and SD-card research source — 13 December 2026

```sterling-work-record
{
  "id": "pending:gti-card-release-20261213",
  "status": "pending",
  "title": "Reconcile GTI-Approx and managed SD-card research",
  "branch": "integration/gti-card-release-20261213",
  "goal": "Prepare completed GTI research and card-guard changes on canonical source without discarding recent StepUp changes.",
  "scope": "Source from #1022 and #1020; GTI research-only, storage safeguards, original pre-open ticker readiness. No order or live changes.",
  "blocker": "Stale unmergeable PRs and inaccessible local tracker; no direct operator host access.",
  "plan": [
    "Copy GTI source and tests from the existing branch; preserve current StepUp classification import.",
    "Reapply SD safeguards and ticker readiness without overwriting current replay attribution.",
    "Run exact candidate focused CI and GTI fixture tests before publication."
  ],
  "verification": [
    "Check imports, shell syntax, focused StepUp tests, GTI unit fixtures and frontend build.",
    "Keep existing research scheduler and pinned source untouched until an explicit new preflight. No broker calls in CI."
  ],
  "validation": [
    "Current host confirmed previous StepUp release and SD launcher preflight; new candidate CI, broker runtime and source parity not yet verified."
  ],
  "reconciliation": "Reconcile with real tracker when available; record candidate and validation status."
}
```


## StepUp Unified end-to-end ablation — 13 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-end-to-end-20261213",
  "status": "pending",
  "title": "Complete original-source Unified batch comparison",
  "branch": "fix/stepup-unified-end-to-end-20261213",
  "goal": "Run all three independently configured challengers from identical real market capture evidence.",
  "scope": "StepUp Unified only; existing pinned scheduler and other strategies untouched.",
  "blocker": "Actual broker capture and authenticated UI verification are unavailable remotely; no real tape from latest pinned revision supplied.",
  "verification": [
    "Check exact candidate source, shell, configuration and provenance invariants; no synthetic market performance.",
    "Freeze explicit research hypotheses before capture and reproduce original report on its exact pin.",
    "Compare all Unified lanes, retain incomplete evidence and report no promotion."
  ],
  "validation": [
    "Operator verified public release 4caa722 and local research preflight on 3a2528b; actual Monday capture remains pending."
  ],
  "reconciliation": "Reconcile with authenticated tracker when accessible."
}
```


## Provisional StepUp Unified adoption — 13 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-prospective-adoption-20261213",
  "status": "pending",
  "title": "Observe adopted combined Unified paper configuration",
  "branch": "fix/stepup-unified-prospective-adoption-20261213",
  "goal": "Prospectively evaluate all three frozen challengers together in a separate Unified-only paper lane.",
  "scope": "Local SD-card observer; no broker requests, original scheduler unchanged, other strategies untouched.",
  "blocker": "Original real market capture not available until regular session; app selector and actual order execution not modified.",
  "verification": [
    "Verify exact source imports, shell syntax and configuration isolation.",
    "Start observer against original frozen capture; confirm lag, missing contract counts and completed input digest."
  ],
  "validation": [
    "Original release and frozen plan preflight confirmed by operator. New observer candidate unverified."
  ],
  "reconciliation": "Reconcile with real tracker when available."
}
```


## Adopted production Unified signals — 13 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-production-signals-20261213",
  "status": "pending",
  "title": "Integrate adopted logic into actual Unified signal workspace",
  "branch": "fix/stepup-unified-production-signals-20261213",
  "scope": "Production manual signals only; original underlying watches and independent capture preserved.",
  "blocker": "Authenticated broker runtime, scoped local settings and actual signal outcomes unverified; no actual order changes.",
  "verification": [
    "Verify focused imports and invariants, build frontend.",
    "Install exact frozen settings in private account-scoped state file and verify live market source/cadence."
  ],
  "validation": [
    "Candidate source only; no market claims."
  ],
  "reconciliation": "Reconcile local tracker when available."
}
```


## Unified date-range and history retention — 13 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-date-range-history-20261213",
  "status": "pending",
  "title": "Repair StepUp Next observed history and add date ranges",
  "branch": "fix/stepup-unified-date-range-history-20261213",
  "goal": "Persist genuine observations and adopted lifecycle events and make individual or ranged dates navigable.",
  "scope": "StepUp Next Unified signal history and shared date navigation; no other strategy or live order changes.",
  "blocker": "Local KITE tracker and historical capture files inaccessible from repository connector. Existing missing sessions require evidence inventory and possible recovery.",
  "plan": [
    "Unify authenticated UI and headless history writer.",
    "Archive modeled lifecycle events without restoring positions.",
    "Add bounded date range navigation."
  ],
  "verification": [
    "Open Today, single prior date, and a range.",
    "Observe actual qualified rows and lifecycle events being saved on next market session.",
    "Inventory historical captures separately before any backfill."
  ],
  "validation": [
    "Candidate only; December 11 history unavailable in screenshot. No actual market or host recovery verified."
  ],
  "reconciliation": "Find/create real KITE item and read back record when local access returns."
}
```


## Unified historical candle recovery — 13 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-minute-recovery-20261213",
  "status": "pending",
  "title": "Expose historical candle reconstruction in Unified history",
  "branch": "fix/stepup-unified-minute-recovery-20261213",
  "goal": "Allow explicit broker-backed minute replay from the selected historical Unified session without mixing it with actual Unified records.",
  "scope": "Unified single-date and expanded date-range session UI and narrowly scoped historical GET timeout; no strategy math, broker orders, storage or scheduler changes.",
  "blocker": "Private KITE tracker unavailable through repository connector; host root storage critical and deployment not authorized by this draft. Exact historical Unified context and option depth absent.",
  "plan": [
    "Reuse the existing authenticated historical endpoint on explicit user action.",
    "Keep reconstructed underlying records separately labeled, with coverage and outcome.",
    "Keep live polling and recorded counts unchanged."
  ],
  "verification": [
    "Select Unified single date 2026-12-10 and click Reconstruct from broker candles; compare 42/42 coverage and 87 reconstructed signals against the prior authenticated response.",
    "Select a date range including 2026-12-07 through 2026-12-11, expand each session, and reconstruct separately.",
    "Verify errors and partial coverage are explicit and recorded Unified entry counts remain unchanged."
  ],
  "validation": [
    "Operator authenticated endpoint returned 42 covered instruments and 87 minute proxies for 2026-12-10. UI source patch not built or browser verified; other four days unverified."
  ],
  "reconciliation": "Find/create KITE tracker item after host access is restored, preserve this record and verify the saved status."
}
```

```sterling-work-record
{
  "id": "pending:stepup-compact-history-20261213",
  "status": "pending",
  "title": "Compact Unified history with list/card toggle",
  "branch": "fix/stepup-compact-history-20261213",
  "goal": "Show a single bounded signal board per selected Unified session, not repeated explanation sections or an unbounded stack.",
  "scope": "Unified historical presentation only; preserve existing Sectoral history, PHP, strategy math, data, research timers and disabled live execution.",
  "blocker": "Private KITE runtime tracker unavailable to repository connector. Actual repeated production DOM not captured. Production browser verification pending. Review P1 exchange identity finding addressed in both layouts.",
  "plan": [
    "Render a shared deduplicated source list and 10-row pages.",
    "Toggle PHP-style list and expandable cards without refetching.",
    "Keep diagnostics collapsed and replay provenance visible; distinguish unknown counts from zero."
  ],
  "verification": [
    "In StepUp Next > Unified choose Single date and December 10, 2026. Confirm one signal board and replay provenance.",
    "Check 10 rows per page, Next/Previous, CE/PE and search; toggle cards and confirm same page and data.",
    "Select a different date or Date range and confirm only selected session is shown; verify Today and Sectoral unchanged."
  ],
  "validation": [
    "PR #1034. CI run 49126691884: 67/67 tests and production build passed after fixing stale navigation test. Subsequent P1 exchange identity correction and regression test committed; latest CI pending. Production browser verification pending."
  ],
  "reconciliation": "Find or create live KITE item, save PR and deployment evidence, and read back."
}
```

```sterling-work-record
{
  "id": "pending:stepup-publication-compatibility-20261213",
  "status": "pending",
  "title": "Unblock Unified UI publication without broker restart",
  "branch": "fix/stepup-publication-compatibility-20261213",
  "goal": "Recognize exact reviewed research bridge blobs so unchanged backend and API contracts can pass the existing frontend compatibility guard.",
  "scope": "Web manager compatibility classification, regression test and existing validation workflow; no bridge behavior, trading logic, order authorization or scheduler changes.",
  "blocker": "KITE tracker unavailable; operator status showed BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND. Source comparison identifies six unrecognized research files; live journal not yet inspected.",
  "plan": [
    "Keep immutable backend and frontend contract comparisons unchanged.",
    "Accept only reviewed bridge blob identities and regular file modes; reject altered and unknown paths.",
    "Use existing canonical deployment and verify the exact public release and backend preservation."
  ],
  "verification": [
    "Run bash scripts/deploy.sh and ./sterling.sh status.",
    "Confirm release target and local/public release match, no pending update or error, and backend remains healthy."
  ],
  "validation": [
    "Compared running 4442922be327fa26cad2ef68e7383aac8abc0d6e with target 21d0c58d6f70fdbefeaa5e75d205fb76182a4476; no backend changes in Git comparison. Inspected pinned guard, bridge source and canonical web activation. Regression tests added; execution pending."
  ],
  "reconciliation": "Reconcile real KITE task and deployment evidence when tracker accessible."
}
```

```sterling-work-record
{
  "id": "pending:instabox-first-execution-20261213",
  "status": "pending",
  "title": "Persist InstaBox-first execution directive",
  "branch": "main",
  "goal": "Avoid operator terminal commands unless authorized InstaBox execution is blocked or operator intervention is necessary.",
  "scope": "Repository contributor instructions only; no workflow, runtime or trading changes.",
  "blocker": "Private KITE runtime tracker and authenticated InstaBox terminal unavailable in current connector session.",
  "plan": [
    "Add owner directive to AGENTS.md.",
    "Preserve approval, production cutover and safety constraints."
  ],
  "verification": [
    "Read AGENTS.md on main and dev and confirm the new directive."
  ],
  "validation": [
    "Repository source inspected; instruction-only change, no runtime tests required."
  ],
  "reconciliation": "Save directive tracking in KITE when accessible and read back."
}
```

```sterling-work-record
{
  "id": "pending:stepup-web-activation-20261213",
  "status": "pending",
  "title": "Unblock verified connecting-phase web manager activation",
  "branch": "fix/stepup-web-activation-20261213",
  "goal": "Permit web-only manager activation during a verified named-tunnel reconnect.",
  "scope": "Activation preflight, exact regression tests and existing validation workflow; no strategy or backend change.",
  "blocker": "Host deployment log shows staged UI and named tunnel or web-manager ownership preflight failure. Host status shows connecting with matching signed identities and healthy owned backend; hostname configuration has not independently been read.",
  "plan": [
    "Keep existing named tunnel/source checks and rollback.",
    "Permit connecting only with matching exact local/public release identities, owned gateway and backend.",
    "Print precise failure reason without credentials."
  ],
  "verification": [
    "Run canonical local deploy and inspect exact public/local release status.",
    "Verify backend PID unchanged."
  ],
  "validation": [
    "Host log and status inspected; regression added; execution pending."
  ],
  "reconciliation": "Update private tracker when accessible."
}
```

## StepUp Unified full-universe coverage evidence — 13 December 2026

```sterling-work-record
{
  "id": "pending:stepup-unified-coverage-evidence-20261213",
  "status": "pending",
  "title": "Full-universe StepUp scanner reliability and matched rank evaluation",
  "branch": "fix/stepup-unified-coverage-evidence-20261213",
  "pr": "https://github.com/nageshmadaram/sterling/pull/1041",
  "goal": "Remove artificial manual top-five admission restriction and establish why the original scanner has no qualified signals",
  "scope": "Ticker subscription retries and ingress counters, passive coverage and rejection diagnostics, pre-open manual config validation, all-qualified manual premium evaluation, matched offline rank-compare command. No threshold or live-authority changes.",
  "blocker": "No authenticated production host or InstaBox connector; private KITE tracker unavailable. Dec 10 legacy tape is quote-only with no opening evidence. Full current dynamic market capture and matched PHP reference evidence are not available.",
  "plan": [
    "Review committed source; no GitHub CI trigger or required CI verification",
    "Verify actual preopen enrollment, config, complete-universe coverage and signal lifecycle on authorized host",
    "Run rank-compare on a new completed original-source capture using its exact pin",
    "Compare PHP on a common contemporaneous universe with identical economics; report incomplete observations"
  ],
  "verification": [
    "Runtime coverage counts and opening evidence",
    "Actual CE/PE signal persistence and quote cadence",
    "Matched top-five and all-ranked replay results",
    "Matched PHP results after costs"
  ],
  "validation": [
    "Repository implementation committed; source review only. Builds, local execution, deployment and real-market acceptance NOT RUN. Assistant-added CI trigger removed; no CI dependency.",
    "No fabricated historical signals, no production or live-execution changes."
  ],
  "reconciliation": "Reconcile with private KITE tracker when accessible."
}
```

## StepUp Unified session readiness and rank automation

```sterling-work-record
{
  "id": "pending:stepup-session-readiness-rank-automation-20261214",
  "status": "pending",
  "title": "StepUp Unified session readiness, durable lifecycle and offline rank automation",
  "branch": "fix/stepup-session-readiness-and-rank-automation-20261214",
  "goal": "Improve real full-universe enrollment and modeled signal persistence; produce rank comparison on same recorded market inputs",
  "scope": "Explicit missing-token subscription recovery; archive actual unresolved lifecycle events on retirement, retry unsaved events; validate research session settings separately from PaperLane friction; automated post-capture rank comparison with exact storage reserve. No change to trading thresholds or authorization.",
  "blocker": "Private production runtime and KITE tracker unavailable to connector. Installed research timer is pinned to a source checkout whose revision is unverified. Genuine current-session opening observations and comparable PHP/Unified market inputs not supplied. Legacy 10 December capture is not sufficient.",
  "plan": [
    "Verify actual preopen complete-universe subscription and opening coverage on authorized production host",
    "Verify emitted option events and terminal unresolved outcomes persist; no inferred exits",
    "Verify new pinned research source and configuration; obtain complete same-session capture and automated rank comparison",
    "Evaluate PHP only on comparable contemporaneous inputs; do not treat legacy 42-symbol comparator as full dynamic universe"
  ],
  "validation": [
    "Source changes committed; local execution, build and real-data tests not run. No GitHub CI requested.",
    "Targeted regression definitions added; no claim of passing tests."
  ],
  "reconciliation": "Reconcile durable record into private KITE tracker when available."
}
```

## Unified historical qualification recovery — P0

```sterling-work-record
{
  "id": "pending:stepup-unified-history-p0-20261213",
  "status": "pending",
  "title": "Unified date-specific historical qualification recovery",
  "branch": "fix/stepup-unified-history-p0-20261213",
  "pr": "https://github.com/nageshmadaram/sterling/pull/1043",
  "goal": "Eliminate legacy 42-symbol fallback and recover all genuine Unified qualified ranks from date-specific original captures",
  "scope": "Date/range history, separate replay archive and offline recovery using exact frozen source, automatic export from authorized pinned daily capture, scope and card storage safeguards. Legacy history retained only in settings.",
  "blocker": "No production host access; historical original Unified capture inventory and research scheduler pin unverified. Dec 10 legacy quote-only tape does not establish original ticker qualification.",
  "validation": [
    "Source reviewed and targeted regression definitions added; not executed. No GitHub CI requested.",
    "Actual historical reconstruction and host deployment remain unverified."
  ],
  "verification": [
    "Identify retained original-source capture manifests and matching clean source pins.",
    "Reproduce report and verify recovered full-universe qualified ranks, account isolation, missing-data and range behavior.",
    "Validate on host and update separate pinned daily research scheduler only with explicit operator-approved configuration."
  ]
}
```


## Prevent simulation snapshot writes from stalling the event loop — 14 December 2026

- Status: pending tracking; isolated source change prepared through connected GitHub access.
- Branch: `fix/sqlite-contention-runtime-snapshots-20261214`.
- Scope: simulation equity snapshot persistence and lifecycle alert schema initialization only. No broker calls, trade decisions, order permissions, SAFE_MODE, HALT or deployment changes.

```sterling-work-record
{
  "id": "pending:sqlite-contention-runtime-snapshots-20261214",
  "status": "pending",
  "title": "Keep SQLite snapshot and lifecycle alert contention off the async runtime path",
  "branch": "fix/sqlite-contention-runtime-snapshots-20261214",
  "goal": "Prevent simulation equity snapshot SQLite waits from blocking the asyncio event loop, preserve lifecycle alerts on schema-lock errors, and bound critical-notification backlog work and log volume without dropping alerts.",
  "scope": "backend/app/services/simulation/sim_runtime.py, backend/app/services/notifications/telegram_lifecycle.py, backend/app/services/notifications/notification_router.py, backend/app/services/notifications/channels.py, backend/app/services/apex_signals.py, backend/app/services/apex_signal_history.py, backend/app/services/price_rules.py, backend/app/services/exchanges/kite/ticker_manager.py, and backend/app/services/ema_trend/scanner.py. Move confirmed blocking database operations off async callbacks; keep each simulation snapshot read and write inside one ledger transaction so it cannot combine states across a concurrent virtual fill. Bound and summarize alert escalation; treat durable in-app persistence as delivery and absent push devices as skipped. No strategy thresholds, stop rules, broker order logic, control-plane state or live authorization changes. Offload confirmed synchronous database work from async paths; bound and summarize alert escalation; treat durable in-app persistence as delivery and absent push devices as skipped. No strategy thresholds, stop rules, broker order logic, control-plane state or live authorization changes.",
  "blocker": "The configured InstaBox execution environment and local Sterling runtime/To-do database are not attached to this session, and no InstaBox connector or CLI is available. Source review and GitHub operations are available; host runtime verification and authenticated KITE To-do read-back cannot be performed here.",
  "plan": [
    "Move the synchronous per-owner simulation equity snapshot pass to asyncio.to_thread and keep its account reads plus write in one transaction.",
    "Move lifecycle schema initialization into the existing SQLite OperationalError handler so busy initialization retains the alert in the bounded spool and mirrors it to the router.",
    "Bound each stale-critical escalation pass to 100 rows, cache channel configuration per owner, and replace per-alert ERROR logs with one backlog summary while preserving all records and delivery attempts.",
    "Move EMA Trend scan-start config reads, active-job lookup and queue write off the event loop; await it from both the runner and API endpoint.",
    "Review the patch and record actual validation without running unrequested tests.",
    "After operator publication, confirm snapshots continue to be recorded and lifecycle alerts drain after contention clears; reconcile with the real KITE To-do item when the runtime is available."
  ],
  "verification": [
    "1. After the change is deployed, observe a simulation pass during SQLite write contention; the event-loop watchdog must not attribute time waiting for an equity snapshot to the event-loop thread.",
    "2. Trigger lifecycle alert outbox initialization while another writer holds the SQLite lock; expect the event to be mirrored and retained in the bounded spool, then flushed after the lock clears.",
    "3. Confirm a subsequent same-minute retry records one equity snapshot and duplicate timestamps remain idempotent via the existing INSERT OR REPLACE behavior.",
    "4. With a stale critical backlog, confirm each dispatcher pass escalates no more than 100 records, emits a single summary line, and leaves every notification retained in the centre until acknowledged.",
    "5. With no open tab or push registration, confirm durable in-app alerts stop generating retry failures and appear in the REST-backed alert centre on next login; test-send still reports a missing live recipient.",
    "6. Confirm the event-loop watchdog no longer attributes delays to the observed APEX persistence, Price Rules registry, Snapback tick query, or simulation snapshot call sites."
  ],
  "validation": [
    "Reviewed the current main source and confirmed synchronous snapshot writes occur in run_pass and lifecycle _init() was outside the OperationalError spool handler.",
    "Runtime stacks directly identified APEX persistence, Price Rules config read, Snapback stop-monitor warehouse read, simulation snapshots, and EMA Trend scan-start repository writes on the event loop. The candidate offloads these paths; snapshot reads and writes share one ledger transaction.",
    "Channel logs showed no open Sterling tab and no registered push device. Channel source confirmed in-app rows are durable in the outbox and fetched by REST, while missing web-push devices have no delivery destination. Updated semantics while preserving alert records and test-send errors.",
    "The candidate now offloads all stack-confirmed synchronous SQLite paths, plus EMA Trend scan-start repository work. No tests, build, host execution, deployment, database mutation or broker action was run."
  ],
  "reconciliation": "When the configured Sterling host/runtime is available, find or create the real KITE To-do item, save the branch and verification results, read back its actual 12-character ID, and mark this record reconciled with todo_id while preserving this history."
}
```

User summary: Keep simulation snapshot SQLite waits off the event loop, retain alerts during schema locks, and bound critical backlog escalation.
User detail: Run the complete simulation snapshot query/write pass in a worker thread.
User detail: Route lifecycle schema-lock errors through mirror-and-spool; batch critical alerts at 100 per pass.
User detail: Treat stored in-app alerts as durable and skip push when no devices are registered.
User detail: Offload EMA Trend scan-start DB operations and keep snapshot state reads/writes consistent with virtual fills.
Why it matters: Database contention should not freeze the API or tick loop, and unavailable notification clients should not create endless retry storms.

Delivery status: PR 1050 open on an isolated branch; not merged, deployed or verified on the operator host. The current Snapback report traceback was absent from the supplied log extract.
Verification: 1. Observe event-loop health during snapshot contention. 2. Force an initialization lock and confirm spool/mirror then flush. 3. Confirm the next pass records the snapshot.
Validation: Source review only; no tests or builds run, and no runtime or deployment verification is claimed.

### Storage-growth update pending — saved To-do1dced5301139

Update of the existing live To-do failed on2026-12-16 with `sqlite3.OperationalError: database is locked`. The item exists and remains in progress. Pending update: diagnosed hourly Snapback full-backup partials; implemented pinned SQLite snapshot, bounded copy deadline, whole-package admission before attempts, and dated capture-budget reservation. Existing partials and raw evidence preserved. Local64backup/restore/growth checks passed before whole-package preflight addition; final tests/publication/deployment remain pending. Reconcile this update and read back after the runtime is available.

Reconciled on2026-12-16: saved To-do `1dced5301139` was successfully updated and read back after deployment `91ed8d5f577745890b38ae8f9fd828d39e45e8c2` (PR1064). Status: `reconciled`. All95final checks passed locally and on InstaBox. Existing partial backups remain present; current live allocation admission protects the1GiBcapture budget. The earlier failed update above remains as history.
## New and Classic Sterling interface — 16 December 2026

- Status: pending; local implementation and validation complete. Live KITE > To-do reconciliation remains unavailable.
- Branch: `main`.
- Goal: let each user choose the New or Classic Sterling UI independently of the selected theme, with a reversible and persisted preference.
- Scope: frontend appearance migration, shell/layout routing, Profile > Appearance selector, mobile interface switches, page transitions, tests and product/design documentation. No authentication, authorization, broker, order, risk or trading behavior changes.
- Blocker: the authenticated Sterling operator backend/runtime is not attached, so a real KITE > To-do item cannot be created or read back.
- Plan:
  1. Persist `interfaceMode` with legacy-theme migration so current users keep their effective shell.
  2. Add accessible New/Classic cards in Profile > Appearance and mobile shortcuts, guarding unsaved settings drafts.
  3. Decouple the shell and layout from theme selection while preserving the chosen palette; add reduced-motion-aware page transitions.
  4. Run focused frontend tests and the production build; reconcile with KITE > To-do when its runtime is available.
- Verification:
  1. `npm test -- --run src/appearance/appearance.test.tsx src/pages/__tests__/WorkspaceRouter.test.tsx`.
  2. `npm run build`.
  3. Once the operator runtime is available, create/update and read back the real KITE > To-do item.
- Validation: 77 focused tests passed across 2 files; the frontend type-check and production build passed. Browser-only visual inspection could not pass authentication because the local backend returned 502 for `/api/v1/auth/me`. No live order or broker action was performed.

```sterling-work-record
{
  "id": "pending:sterling-interface-editions-20261216",
  "status": "pending",
  "title": "Add reversible New and Classic Sterling interface editions",
  "branch": "main",
  "goal": "Let each user choose a complete New or Classic Sterling layout, independent from their theme, with saved selection and no loss of existing shell choice.",
  "scope": "Appearance preference and migration, WorkspaceRouter/KITE/media/account shell selection, Profile > Appearance, mobile navigation, responsive tokens, reduced-motion-aware page transitions, focused tests and docs. Presentation only; no trading controls, authorization, broker or order logic.",
  "blocker": "The live authenticated Sterling operator backend/runtime is not attached, so KITE > To-do create/update and read-back cannot be verified.",
  "plan": [
    "Persist interfaceMode and migrate older saved appearances from their effective pre-existing shell.",
    "Add accessible Profile > Appearance edition cards and mobile shortcuts, protecting unsaved settings drafts.",
    "Select shell/layout by interface mode rather than theme; keep palette and motion preferences independent.",
    "Validate migration, switching, responsive route selection, frontend tests and production build; reconcile the actual tracker item when available."
  ],
  "verification": [
    "Run the focused appearance and WorkspaceRouter test files.",
    "Run the frontend type-check and production build.",
    "When the authenticated runtime is available, find or create the KITE > To-do item, save the goal and checks, then read back the real saved identifier."
  ],
  "validation": [
    "The focused appearance and WorkspaceRouter suites passed: 77 tests across 2 files. The frontend type-check and production build succeeded.",
    "Local browser rendering reached the Sterling app, but visual inspection was blocked by the unavailable backend returning 502 for /api/v1/auth/me.",
    "No broker, order, risk or production state was accessed or changed."
  ],
  "reconciliation": "When the operator runtime is accessible, search KITE > To-do for this goal, create or update the matching real item, read back its saved ID, then replace this pending status with the actual reconciliation result. Do not invent an ID."
}
```

## Arc strategy and backtest reliability RCA — 25 November 2026

## Focused Sterling New interface — 16 December 2026

```sterling-work-record
{
  "id": "pending:sterling-focused-new-interface-20261216",
  "status": "pending",
  "title": "Implementing the focused Sterling New interface",
  "branch": "main",
  "goal": "Apply the approved quieter prototype to Sterling's New interface, reducing visible controls, repeated copy and card framing while preserving account data, navigation and safety states.",
  "scope": "StellarKiteLayout, StellarDashboard, StellarKitePulse, PositionsPane, OrdersPane, PortfolioPane, SterlingWatchList, KiteActionButtons, EngineToolbar, AdaptiveEdgeRightSidebar, Profile > Appearance and navigation settings, Help/About surfaces, Administration tier disclosure, Releases navigation styling and focused UI tests. Classic edition, trading behavior, authorization and broker operations remain unchanged.",
  "blocker": "No configured Sterling tracker runtime exists at /root/.local/share/sterling/runtimes, so KITE > To-do cannot be updated or read back in this environment.",
  "plan": [
    "Simplify the New KITE shell: remove duplicate ticker copy and collapse secondary view controls behind one menu.",
    "Reduce the overview to three key metrics, market history and portfolio, with secondary analytics available on demand.",
    "Keep safety, connection, freshness and error states accurate and discoverable; leave Classic and trading behavior unchanged.",
    "Run the smallest relevant UI tests and frontend build, then reconcile this record with the live tracker when its runtime is available.",
    "Complete the prototype route audit at mobile and desktop widths, then continue auditing New-only production modules for alignment and repeated UI noise."
  ],
  "verification": [
    "1. Open Profile > Appearance and select New; expect three key figures, NIFTY 50 history, portfolio and visible execution safeguards.",
    "2. Navigate to Positions, Orders and Holdings; expect each existing module and its actions to remain available.",
    "3. Open More account and market data; expect capital, movers and calendar details to be available.",
    "4. At 390 px, confirm the Holdings title and rows align without horizontal overflow; switch to Classic and back to confirm the saved edition.",
    "5. Click through Positions, Orders, Holdings, Watchlist, Signals, Profile and Help at phone and desktop widths; expect clear heading-to-content alignment and no horizontal overflow."
  ],
  "validation": [
    "Focused dashboard, preference, trading-view, portfolio-exit, watchlist and signal-navigation suites passed: 59 tests across 6 files.",
    "The frontend production build succeeded. Vite reported a large-chunk advisory for KiteRuntime.",
    "All eight prototype routes were inspected at 390 px and 1440 px; page headings and route content align, with no horizontal overflow.",
    "Production ledger summaries and table wrappers are flatter; the redundant selected-position metric and repeated order-count copy were removed without changing trade handlers.",
    "New watchlist rows keep Buy, Sell and More visible, with chart, depth, ticker, basket and removal actions available in the keyboard-focusable More menu; Classic keeps its quick actions.",
    "New signal tabs use readable title case; Classic retains uppercase labels and all strategy-selection behavior.",
    "Profile > Appearance explains New and Classic in plain language and removes the duplicate nested heading in New while retaining it in Classic.",
    "New Profile navigation settings no longer repeat the section title; the explanation about hidden shortcuts remains visible.",
    "New Profile sessions keeps one heading while preserving the explicit sign-out context and actions.",
    "Embedded Help/About pages use the New shell's existing header rather than repeating the SterlingHQ brand; Classic keeps its route breadcrumbs.",
    "New Releases tabs use a simple underline instead of a boxed button group; route and deep-link behavior is unchanged.",
    "New Administration keeps tier counts and their draft-safe shortcuts available in a collapsed native disclosure; the tier filter stays visible, and Classic retains the full row.",
    "Focused Profile, appearance, navigation and Help regressions passed: 50 tests across 4 files; Releases tests passed 9/9.",
    "Administration and Releases regressions passed: 27 tests across 2 files.",
    "The production build succeeds; Vite reports the existing large KiteRuntime chunk advisory.",
    "The local Sterling preview could not authenticate because /api/v1/auth/me returned HTTP 502; live New/Classic UI inspection remains blocked.",
    "No broker, order, risk or production state was accessed or changed.",
    "Production visual verification remains blocked by the auth API failure; source-level changes and focused tests are verified."
  ],
  "reconciliation": "When the Sterling tracker runtime is available, find or create the actual KITE > To-do item, save the implementation and verification details, read back its real ID, and update this record to reconciled without deleting its history."
}
```

User summary: Simplify the New Sterling workspace to match the approved Focus prototype.
User detail: Remove duplicated market/status copy and reduce the visible view and density controls.
User detail: Focus the overview on key account figures, market history and portfolio, with secondary analytics available on demand.
Why it matters: Traders can scan important information faster without losing navigation, account-state visibility or existing trading safeguards.
Delivery status: Local implementation and verification are complete on `main`; uncommitted and not deployed.
Verification: 1. Open Profile > Appearance and choose New; confirm three figures, NIFTY 50 history, portfolio and visible execution safeguards. 2. Open Positions, Orders and Holdings; confirm their actions remain. 3. Open More account and market data; confirm secondary details. 4. At 390 px, confirm Holdings title/rows align and no horizontal overflow; switch to Classic and back. 5. Click through Positions, Orders, Holdings, Watchlist, Signals, Profile and Help on phone and desktop; confirm headings and content align without overflow.
Validation: 59 earlier New-interface tests passed across 6 files; follow-up Profile, navigation and Help tests passed 50/50 across 4 files; Administration and Releases passed 27/27 across 2 files. The production build succeeded with the existing KiteRuntime chunk-size advisory. All eight prototype routes were inspected at 390 px and 1440 px with aligned headings and no horizontal overflow. Production visual inspection remains blocked because authentication returned HTTP 502.


## Sterling UI, performance and data transport upgrade — 16 December 2026

- Status: PR #1073 merged and deployed as `b8b00576c465de19cbd4332ed102a2f2df27ea45`; authenticated browser verification remains pending.
- Branch: `feature/sterling-ui-data-transport-upgrade`.
- PR: https://github.com/nageshmadaram/sterling/pull/1073
- Commits: `6378c29ac`, `16d377253`, `b5a60259f`, and `27b2040ca`.
- Goal: combine the selectable Sterling UI redesign and request-churn improvements with authenticated replay streaming and cancellable data reads.
- Scope: existing UI/performance commit `6378c29ac` plus replay SSE parsing/reconnect/fallback, shared raw-response transport, request cancellation, and selected Query cancellation call sites. No trading logic, authorization policy, broker/order behavior, or live execution changes.
- Blocker: no configured Sterling tracker runtime exists at `/root/.local/share/sterling/runtimes`, so KITE > To-do create/update and read-back cannot be verified.
- Plan:
  1. Preserve the committed New/Classic interface selection, shared design system, and prior polling/session retry improvements.
  2. Route authenticated simulation events through the shared API client without placing credentials in URLs; add chunk-safe SSE parsing, bounded reconnects, and polling fallback.
  3. Abort replay streams on tab suspension, replay state changes, and unmount; pass query cancellation signals through selected admin, settings, alerts, and trading-control reads.
  4. Run focused frontend tests, the production build, and diff checks; open a PR without merging or deploying.
- Verification:
  1. In an authenticated Sterling build, open Profile > Appearance and switch between New and Classic; expect each layout and selected theme to remain independently selectable.
  2. Start a simulation replay with stream support enabled; expect progress and ledger updates over the authenticated event stream, with polling fallback if the stream disconnects.
  3. Hide and restore the browser tab during replay; expect the stream to stop while hidden and the foreground state to resync without duplicate ledger rows.
  4. Navigate away from admin/settings/alerts reads; expect obsolete requests to receive cancellation rather than finish in the background.
  5. Treat this PR as review-only until separately merged and deployed; no live trading or broker action is part of verification.
- Validation: 23 focused tests passed across 7 files; frontend TypeScript and production build passed; `git diff --check` passed. Vite emitted its existing config-loader advisory. No final authenticated browser check, PR CI result, merge, or deployment is claimed.

```sterling-work-record
{
  "id": "pending:sterling-ui-data-transport-20261216",
  "status": "pending",
  "title": "Upgrade Sterling UI, performance and data transport",
  "branch": "feature/sterling-ui-data-transport-upgrade",
  "goal": "Deliver the reversible New/Classic Sterling redesign, reduce avoidable request churn, and improve authenticated replay updates and cancellation without changing trading authorization or order behavior.",
  "scope": "Existing commit 6378c29ac for UI, shared styles, interface selection and polling/session retry improvements; current frontend API transport, SSE parser and replay lifecycle; selected React Query cancellation call sites and focused tests. No backend, broker, order, risk or live-entry changes.",
  "blocker": "No configured Sterling tracker runtime exists at /root/.local/share/sterling/runtimes, so KITE > To-do create/update and read-back cannot be verified.",
  "plan": [
    "Include the existing UI/performance commit and finish the authenticated fetch-based replay SSE migration.",
    "Keep stream parsing bounded, reconnect with backoff, use delta polling as fallback, and abort on hide, state change and unmount.",
    "Pass query abort signals into selected frequently refreshed or prefetched reads without mechanically rewriting unrelated call sites.",
    "Run the focused frontend tests and production build, then open a review-only PR and reconcile the live tracker when its runtime is available."
  ],
  "verification": [
    "1. In an authenticated Sterling build, switch New and Classic in Profile > Appearance and confirm each preserves the selected theme.",
    "2. Run an authenticated simulation replay with streaming enabled; expect progress and ledger updates, with polling fallback after a stream failure.",
    "3. Hide then restore the tab; expect stream cancellation while hidden and one foreground resync without duplicate rows.",
    "4. Navigate away from selected admin/settings/alerts reads; expect obsolete query requests to abort.",
    "5. Confirm PR #1073 is merged and the deployed release reports the expected revision; verify authenticated behavior separately."
  ],
  "validation": [
    "Seven focused frontend test files passed: 23 tests, including SSE parsing, API abort propagation, replay stream frame handling and cleanup.",
    "Frontend TypeScript and production build passed; Vite reported its existing config-loader advisory.",
    "git diff --check passed. Authenticated browser inspection and PR CI results remain unverified.",
    "PR #1073 merged as b8b00576c465de19cbd4332ed102a2f2df27ea45. The saved host status reports matching backend, local frontend and Cloudflare revisions with no release error. Live authenticated browser behavior remains unverified."
  ],
  "reconciliation": "When the operator runtime is accessible, search KITE > To-do for this goal, create or update the real item with branch, PR URL, commits, verification and release details, read back its genuine saved ID, then preserve this record and mark it reconciled."
}
```

User summary: Sterling now pairs a reversible New/Classic interface with more reliable, lower-churn data updates.
User detail: Authenticated replay events use a shared fetch stream with safe parsing, reconnect backoff, polling fallback and lifecycle cancellation.
User detail: Selected settings, admin, alert and trading-control reads now cancel when no longer needed.
Why it matters: Operators get fresher replay state with fewer unnecessary requests while existing trading safeguards remain unchanged.

Delivery status: PR #1073 merged as `b8b00576c465de19cbd4332ed102a2f2df27ea45`. The saved host status reports matching backend, local frontend and Cloudflare revisions. Live authenticated browser verification remains pending.
Verification: 1. Switch New/Classic in Profile > Appearance and confirm theme independence. 2. Start an authenticated simulation replay and confirm streamed progress, then hide/restore the tab and confirm clean resync. 3. Navigate away from selected reads and confirm obsolete requests cancel.
Validation: 23 focused tests passed across 7 files; frontend TypeScript, production build and `git diff --check` passed. The production build reported an existing Vite config-loader advisory. Authenticated browser verification and live KITE > To-do reconciliation remain pending.
