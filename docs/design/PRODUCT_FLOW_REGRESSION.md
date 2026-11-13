# Sterling product-flow regression cases

Date: 8 November 2026, Asia/Kolkata. Tracking: `201913831feb`.

The catalogue covers 28 application flow families with concrete expected outcomes. It combines real built-interface browser fixtures, mounted HTTP permission tests, controlled React tests, server safety contracts, native UI publication/process-observation tests and private media-template fixtures. Every flow lists its evidence boundary. A server contract test is not described as a complete browser-to-real-broker journey.

Run the selected regression set from `frontend`:

```sh
STERLING_TEST_PYTHON=/path/to/configured/backend/.venv/bin/python \
PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/path/to/chrome \
npm run check:flows
```

When running in the canonical checkout, the existing `backend/.venv/bin/python` is discovered automatically. The runner does not install dependencies, borrow a real broker session or start the live backend. Python tests use the existing hermetic fixtures and disposable test databases; an additional test-only plugin blocks TCP connections, including the live loopback backend. Browser tests use intercepted synthetic APIs. Media tests own a static preview server; no live stream or broker action is needed.

Open `frontend/test-results/product-flow-report/index.html`. It shows failed assertions, incomplete/not-run scopes and passed linked scopes, with concrete case names and procedures. Raw JSON, JUnit and logs are alongside it. Source fingerprints identify historical results after code changes. A skipped case, missing report, collection error or retry-only pass is never a plain pass.

For a focused run, use `npm run check:flows -- --suite=browser` (or `backend`, `ui`, `media`). A focused invocation clears the previous aggregate inputs rather than mixing old passes into a new run. Other scopes remain **not run**. `npm run check:flows:report` rebuilds the view of the last recorded inputs and flags a changed source fingerprint. A successful focused command means its executed checks passed; it does not certify the missing scopes.

The catalogue is [the maintained source](../../frontend/scripts/product-flow-catalog.json); [the report integrity tests](../../frontend/scripts/product-flow-report.node-test.mjs) guard against false green results. Extend a flow's linked checks when implementing new behavior and add an explicit family for a new product flow. A new endpoint still needs the existing mounted-route authentication guard, positive/negative authority cases and its domain behavior tests.

## Test cases

### F01 · Sign in, refusal and local sign out

Area: Account. Stable ID: `identity`.

1. Open sign-in without a session; protected content must stay hidden.
2. Submit valid synthetic credentials; choose a granted workspace.
3. Sign out; return to sign-in with local tokens removed.
4. Wrong/expired credentials must show an error without a false signed-in state.

Linked automation:

- `browser` · `frontend/e2e/product-flows.spec.ts` · title filter `@flow:identity`
- `backend` · `backend/tests/unit/test_auth_endpoint_hardening.py`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F02 · Workspace permissions and orientation

Area: Account. Stable ID: `workspace`.

1. Check every preset at320/390/960/1440px.
2. Only granted visible workspaces mount their content.
3. Open a workflow guide with keyboard or pointer; it must never trade.
4. Reduced motion, illustration-off and GPU fallback retain usable destination actions.

Linked automation:

- `browser` · `frontend/e2e/product-flows.spec.ts` · title filter `@flow:workspace-guide|@flow:hub-return`
- `ui` · `frontend/src/pages/__tests__/WorkspaceRouter.test.tsx`
- `ui` · `frontend/src/components/__tests__/WorkspaceChooser.test.tsx`
- `ui` · `frontend/src/components/stellar/__tests__/StellarHub.test.tsx`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F03 · Request workspace access

Area: Account. Stable ID: `access-request`.

1. Navigate to a denied but visible workspace without sending a request.
2. Submit explicitly; show pending/granted/rejected/error accurately.
3. Hidden workspaces must not offer requests.

Linked automation:

- `browser` · `frontend/e2e/product-flows.spec.ts` · title filter `@flow:access-request`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F04 · Profile and unsaved drafts

Area: Account. Stable ID: `profile`.

1. Edit name/photo; cancel and save through the existing owner.
2. Back/Escape must preserve or explicitly discard unsaved edits.
3. Theme changes must not reset account form identity.

Linked automation:

- `browser` · `frontend/e2e/stellar-account.spec.ts` · title filter `Stellar account`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F05 · Session revocation and tenant isolation

Area: Account. Stable ID: `session-security`.

1. Expired, suspended, impersonated and anonymous public requests must fail closed.
2. Revoke sessions and verify the next protected request is denied.
3. A previous account cache must not grant access to a new account.

Linked automation:

- `backend` · `backend/tests/unit/test_auth_environment_hardening.py`
- `backend` · `backend/tests/unit/test_auth_endpoint_hardening.py`

Scope: Automated server contracts. Real device/session revocation acceptance is not performed by this runner.

### F06 · Navigation, focus and back

Area: Experience. Stable ID: `navigation`.

1. Use command search, arrows, Enter, Escape and restore focus.
2. Switch theme/workspace without recreating persistent desktop media.
3. Phone back closes the current UI layer before leaving the workspace.

Linked automation:

- `browser` · `frontend/e2e/application-navigation.spec.ts`
- `browser` · `frontend/e2e/stellar-architecture.spec.ts` · title filter `global commands|sidebar|focused tools`
- `ui` · `frontend/src/components/stellar/__tests__/StellarAppShell.test.tsx`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F07 · All-theme readability and geometry

Area: Experience. Stable ID: `themes`.

1. Check light/dark/Europe/Magic/Magic Dark/Stellar/Stellar Dark.
2. Measure computed text contrast and horizontal bounds.
3. Check expanded panels, long content, dialogs, zoom and reduced motion.

Linked automation:

- `browser` · `frontend/e2e/theme-contrast.spec.ts`
- `browser` · `frontend/e2e/product-flows.spec.ts` · title filter `@flow:workspace-guide`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F08 · Administrator directory and GitHub grants

Area: Administration. Stable ID: `admin-access`.

1. Select a user; Access shows Kite/Echo/Space/GitHub with actual policy state.
2. Save GitHub viewing with the observed revision; retain all other grants.
3. Conflicting or failed saves must retain the draft and never claim success.

Linked automation:

- `browser` · `frontend/e2e/product-flows.spec.ts` · title filter `@flow:github-access`
- `ui` · `frontend/src/components/admin/AccessEditor.test.tsx`
- `backend` · `backend/tests/test_configuration_policy.py`
- `ui` · `frontend/src/components/admin/__tests__/Administration.test.tsx`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F09 · GitHub viewing independent of Kite

Area: Development. Stable ID: `github-view`.

1. Grant Integration/GitHub viewing to a user with Kite disabled.
2. Open /github without mounting the trading runtime.
3. Revoke viewing; the next server read and UI mount must be denied.
4. A policy outage must be shown separately from permission denial.

Linked automation:

- `browser` · `frontend/e2e/product-flows.spec.ts` · title filter `@flow:github-view|@flow:github-denial`
- `backend` · `backend/tests/test_github_viewer_access.py`
- `ui` · `frontend/src/components/kite/__tests__/PullRequestReportPane.test.tsx`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F10 · Shared GitHub App setup and disconnect

Area: Development. Stable ID: `github-connect`.

1. Only the administrator may save Client ID/private key and disconnect.
2. Never return the key or token; clear private file input after a request.
3. Show setup/installation/expired/failed states accurately.

Linked automation:

- `backend` · `backend/tests/test_github_app_connection.py`
- `browser` · `frontend/e2e/delivery-flow.spec.ts` · title filter `configuration|client|setup`

Scope: Synthetic App/network tests. Actual GitHub installation and credentials require an administrator; never generated or entered by this runner.

### F11 · Review and merge safeguards

Area: Development. Stable ID: `github-merge`.

1. Read current head, permissions, protection and real check identities.
2. Require explicit head/reason/confirmation for an allowed manual CI exception.
3. Block stale head, conflicts, revoked permission and required/unknown gates.
4. Unknown timeout results require a fresh read; never blindly resubmit.

Linked automation:

- `backend` · `backend/tests/test_github_merge.py`
- `browser` · `frontend/e2e/delivery-flow.spec.ts` · title filter `manual merge`
- `ui` · `frontend/src/components/kite/__tests__/GitHubMergePanel.test.tsx`

Scope: Synthetic GitHub only. The runner never merges a real pull request or changes branch protection.

### F12 · Commit to publish evidence

Area: Development. Stable ID: `delivery`.

1. Follow main or one PR in horizontal/vertical view.
2. Local/dev/Cloudflare publication needs exact observed source identity.
3. Stale GitHub snapshots, unknown CI execution and mixed backend/UI identities remain explicit.

Linked automation:

- `browser` · `frontend/e2e/delivery-flow.spec.ts` · title filter `actual Pull Requests`
- `backend` · `backend/tests/test_github_delivery.py`
- `ui` · `frontend/src/components/kite/__tests__/DeliveryFlowView.test.tsx`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F13 · Market data, stale fallback and unavailable values

Area: Trading research. Stable ID: `market-data`.

1. Exercise observed, empty, missing, failed and offline responses.
2. Missing measurements remain unknown rather than fabricated zero.
3. Show data age and stale fallback instead of implying a live feed.

Linked automation:

- `browser` · `frontend/e2e/dashboard-data.spec.ts`
- `backend` · `backend/tests/api/test_candles_stale_fallback.py`

Scope: Synthetic data/API contracts; real provider freshness and market-session acceptance remain unverified.

### F14 · SuperTrend signals and visibility

Area: Trading research. Stable ID: `supertrend`.

1. Display representative signal rows at phone/tablet/desktop widths.
2. Rows must be in the viewport above fixed controls.
3. Signals remain research; a displayed signal never proves an order or fill.

Linked automation:

- `browser` · `frontend/e2e/supertrend-visibility.spec.ts`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F15 · Gamma filters and history

Area: Trading research. Stable ID: `gamma`.

1. Switch to Gamma; filter/history row stays aligned and reachable.
2. Open/close history; restore focus and maintain viewport clearance.

Linked automation:

- `browser` · `frontend/e2e/gamma-toolbar.spec.ts`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F16 · Order review and canonical admission

Area: Execution. Stable ID: `execution`.

1. Review account/instrument/quantity/margin/risk before submission.
2. Canonical safety/release/account checks must approve increasing exposure.
3. Recheck authority immediately before send; stale or revoked approval blocks.

Linked automation:

- `backend` · `backend/tests/unit/test_safety_wiring_end_to_end.py`
- `backend` · `backend/tests/unit/test_execution_authority_hardening.py`
- `backend` · `backend/tests/unit/test_release_entry_authority.py`
- `backend` · `backend/tests/unit/test_production_binding_execution_gate.py`

Scope: Server integration with fake brokers. Real order placement is intentionally not executed; live trading remains NO-GO.

### F17 · Durable intent and unknown settlement

Area: Execution. Stable ID: `intent-recovery`.

1. Persist/reserve identity before a fake broker send.
2. Duplicate intent and unknown outcomes require reconciliation.
3. Cancellation, protection, reduction and new exposure retain their distinct contracts.

Linked automation:

- `backend` · `backend/tests/unit/test_execution_unknown_settlement.py`
- `backend` · `backend/tests/unit/test_trade_intent_bridge.py`

Scope: Mocked execution/reconciliation boundaries, not real broker fills or exits.

### F18 · Scoped broker configuration

Area: Integrations. Stable ID: `broker-config`.

1. Only assigned/scoped users may edit the correct connection.
2. Raw secret reveal remains separately protected.
3. Account replacement, revoked grants and stale revision must fail closed.

Linked automation:

- `backend` · `backend/tests/test_configuration_policy.py` · title filter `broker|delegat|reveal`

Scope: Mocked provider only; no real credential edits or connection actions.

### F19 · Telegram and notification authority

Area: Integrations. Stable ID: `notifications`.

1. Manage only assigned recipients and scoped settings.
2. Shared bot tokens and delivery tests remain protected.
3. A saved destination is distinct from a delivered notification.

Linked automation:

- `backend` · `backend/tests/test_configuration_policy.py` · title filter `telegram`

Scope: No real messages are sent. Real notification delivery acceptance is not performed.

### F20 · Radio and TV discovery/playback continuity

Area: Media. Stable ID: `media`.

1. Open Explore in both Radio and TV, including actual host-header mode.
2. Search/select a place, inspect supplied state groups, resize/load more results.
3. Change Earth/Map/Satellite/Terrain and handle tile failures.
4. Player/bottom navigation must not overlap the map; source credits remain reachable.
5. Choose playback explicitly and preserve queue/library/history state.

Linked automation:

- `media` · `frontend/e2e/media/library.spec.ts`
- `media` · `frontend/e2e/media/discovery-geography.spec.ts`

Scope: Private templates and synthetic catalogues/media. Real provider stream availability and full state/city metadata are separate acceptance.

### F21 · Backup identity and restore evidence

Area: Operations. Stable ID: `backup`.

1. Checksums, schema, row counts and frozen release identity must match.
2. Incomplete or stale evidence must remain failed/incomplete.
3. Run a real isolated restore separately before any recovery certificate.

Linked automation:

- `backend` · `backend/tests/unit/test_backup_manifest_identity.py`
- `backend` · `backend/tests/unit/test_backup_manifest_restore_proof.py`

Scope: Unit contracts only. Actual restore proof is separate and must come from dated runtime evidence; never infer recovery from this test pass.

### F22 · All-route authentication coverage

Area: Operations. Stable ID: `auth-surface`.

1. Enumerate mounted route dependencies and the reviewed public allow-list.
2. Keep trading controls authenticated and filesystem access administrator-only.

Linked automation:

- `backend` · `backend/tests/unit/test_route_auth_coverage.py`

Scope: Synthetic automated regression; real operational acceptance remains separate.

### F23 · Broker login, rejection and saved-login recovery

Area: Integrations. Stable ID: `broker-login`.

1. Start or cancel a synthetic assisted login; never silently retry a rejected password.
2. Wrong saved credentials show explicit recovery; saving requires current ownership and scope.
3. Offline login editors, app-code handoff and current session state remain distinct.

Linked automation:

- `backend` · `backend/tests/test_kite_assisted_login.py`
- `backend` · `backend/tests/test_kite_router.py`
- `ui` · `frontend/src/components/kite/__tests__/KiteAssistedLogin.test.tsx`
- `ui` · `frontend/src/components/kite/__tests__/KiteSessionGuardCard.test.tsx`
- `ui` · `frontend/src/components/kite/__tests__/ConnectPane.saved-login-access.test.tsx`

Scope: Mocked brokers and controlled React interactions; no real credentials, sign-ins or external TCP connections.

### F24 · Broker settings and verification sheet geometry

Area: Experience. Stable ID: `broker-sheets`.

1. Check short/long phone viewports and desktop with the actual component CSS.
2. Fields, connection state, recovery and guarded disconnect controls must fit without overlay collision.
3. Acknowledge held-position monitoring risk explicitly; the UI must not imply that API disconnect closes positions.

Linked automation:

- `browser` · `frontend/e2e/broker-account-compact-mobile.spec.ts`
- `browser` · `frontend/e2e/kite-connected-sheet-compact.spec.ts`
- `browser` · `frontend/e2e/kite-rejected-login-mobile.spec.ts`
- `browser` · `frontend/e2e/kite-verification-mobile-matrix.spec.ts`

Scope: Static CSS fixtures plus separate React/server behavioural checks; not a real broker disconnect.

### F25 · Controlled halted maintenance release

Area: Operations. Stable ID: `maintenance`.

1. Require explicit maintenance authorization and the exact reviewed source.
2. Require existing SAFE_MODE/global HALT, zero managed exposure/intents, readable broker inventory without automation, and a passing rollback restore for the actual running backend.
3. Unknown evidence refuses restart; preserve externally held positions and historical manifests/tags.
4. Verify the same service and source identity after maintenance; this never permits new trading entries.

Linked automation:

- `backend` · `backend/tests/unit/test_maintenance_release.py`

Scope: Pure blocker contract tests. No live maintenance, freeze, backup, broker inventory request or restart is performed by this regression runner.

### F26 · Regression report readability and filters

Area: Operations. Stable ID: `regression-report`.

1. Open the generated report at320/390/1440px in light and dark mode.
2. Expand long test names and failure traces; the page must stay within the viewport.
3. Select failed, incomplete and passed filters. Empty filters must explicitly explain that no matching flows are recorded.

Linked automation:

- `browser` · `frontend/e2e/product-flow-report.spec.ts`

Scope: Synthetic report fixtures verify presentation and filtering. Actual run status comes from recorded source and test reports.

### F27 · Backend observation and independent UI publication

Area: Delivery. Stable ID: `runtime-status`.

1. Inspect backend status after a separately authorized service restart.
2. A healthy, same-user engine from this checkout must refresh its observed PID and clear a stale recovery warning.
3. A missing, ambiguous, unrelated or unhealthy process must remain unverified. Other warnings remain visible.
4. Publish compatible UI using the existing gate; incompatible backend/API changes must stay blocked.

Linked automation:

- `backend` · `scripts/tests/test_frontend_only_promotion.py`

Scope: Offline process fixtures and native release-gate tests. These tests never restart or control the running engine. A verified observation does not transfer ownership from systemd to the presentation manager.

Python checks use the repository root and explicitly retain the backend's existing pytest configuration, including its asynchronous fixture settings. Native script cases retain source labels alongside backend cases. Missing labels are explicit report errors and cannot certify a linked flow.

### F28 · Keyboard, landmarks and accessible theme layouts

Area: Interface. Stable ID: `interface-accessibility`.

1. Open all seven themes at 390px and 1440px on the chooser, Kite, Administration, sign-in, TV and Radio.
2. Use Tab and the skip link to reach main content. Check readable controls, landmarks and accessible names.
3. Check account-dialog focus, phone arrow-key tabs, reduced-motion sign-in and the enhanced-interface setting.
4. Status and Replay are actions outside the mobile pane tab group. Their configured visual positions remain unchanged.
5. Open terminal filters using the keyboard. Arrow keys, Home/End, Enter and Escape must work; closed controls must not expose hidden options, and open menus must fit inside the viewport.
6. Refresh an unavailable pane. Updating/Retry text must remain readable throughout the state change, including calm-motion appearance.

Linked automation:

- `browser` · `frontend/e2e/web-interface-guidelines.spec.ts`
- `ui` · `frontend/src/components/kite/__tests__/KiteLayout.workspace.test.tsx`
- `ui` · `frontend/src/components/kite/__tests__/KiteLayout.footerPnl.test.tsx`
- `ui` · `frontend/src/components/kite/__tests__/MobileFooterToggle.health.test.ts`
- `ui` · `frontend/src/components/kite/__tests__/EngineTerminal.footer.test.tsx`
- `ui` · `frontend/src/components/__tests__/WebGuidelinesApp.test.tsx`

Scope: Built application with synthetic API responses. Physical handset, screen-reader and provider acceptance remain separate. Wait for startup readiness before exercising keyboard focus.
