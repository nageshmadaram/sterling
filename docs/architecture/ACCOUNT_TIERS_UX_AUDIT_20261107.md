# Sterling account architecture and UI/UX audit — 2026-11-07

**Status:** source-sampled architectural review and initial design implementation, NOT a
production security certification or end-to-end runtime acceptance. Base reviewed:
`e10dd395cfa1ce0f4722f6c1de8fe33db2fa7d17` on `main`.
Feature branch: `feat/account-tier-experience-20261107`. Existing
release-control draft PR #556 is separate and remains unmerged.

## 1. Stable authorization contract

Do not confuse the four **display/account experiences** with the persisted
security role. Durable database/JWT roles remain `admin` and `user`;
the single platform-admin slot, SQL uniqueness/triggers, audit events, token
versioning and fail-closed configuration/feature policy remain the authority.

| Experience | Feature grants | Editing capabilities | Configuration / trading boundaries |
|---|---|---|---|
| Administrator | Explicit workspace grants; administration is separately protected | Singleton designated identity manages people, connections, access, audit and integrations | Administrator is NOT an implicit live-trading or production-release approval |
| Sterling Pro+ | Kite, Echo, Space (preset; individually editable) | Own-scoped `brokers.create/update` and `telegram.recipients/test` preset | No raw saved-secret reveal; no GitHub merge delegation; no access to another tenant; no live broker bypass |
| Sterling Pro | Kite, Echo, Space preset | No delegated configuration edits by default | Can access only admin-enabled workspaces; Kite access does not override signal/order safety |
| Sterling Basic | Echo + Space only, Kite hidden and denied | No configuration grants | Media session documents and streams must recheck feature policy |
| Custom / restricted | Nonmatching legacy or custom grant combinations | Exactly as independently granted | Cannot be automatically reclassified as Pro+/Pro/Basic |
| Suspended | No new access | No changes | Broker protection workers, historical ownership and audit must remain intact |

**Implementation rule:** these are grant-based *descriptive tiers*, not
billing plans or mutable JWT claims. Server `account_type` is derived from
`account_policy.read` and `configuration_policy.read` and exposed in
`GET /api/v1/auth/me` and the administrator directory. The frontend
does not infer elevated labels from missing/older API responses.

**Intentional non-effect:** selecting a preset never grants live order
routing, broker-session ownership, secret reveal, administrative
management, production publication or a risk-gate waiver.

## 2. Inspected artifact/flow register

Evidence types: **CODE REVIEW** means source inspected in this pass;
**NOT EXECUTED** means interactive, integration or live behavior unverified.
This is a register, not a claim of exhaustive application coverage.

| Domain / flow | Key artifacts | Code finding / preservation rule | Status |
|---|---|---|---|
| Singleton admin lifecycle | `auth/account_policy.py`, `auth/user_store.py` | Platform slot + unique-index/triggers protect singleton admin; no second admin template | CODE REVIEW |
| Login / refresh / revocation | `api/v1/endpoints/auth.py`, `core/auth.py` | JWT verified; token_version checked; remote anonymous seam reviewed and Host rule strengthened | CODE REVIEW; runtime NOT EXECUTED |
| User create, edit, suspend | `sterling_users.py`, `operator_credentials.py` | Existing atomic user creation/revision/audit and session revocation reused | CODE REVIEW; runtime NOT EXECUTED |
| Basic / Pro / Pro+ onboarding | `InitialAccess.tsx`, `SterlingUsersPanel.tsx` | Interactive preset editor; grants sent through existing validated server request | IMPLEMENTED; tests NOT EXECUTED |
| Admin user directory | `Administration.tsx`, `admin_connections.py` | Server-derived tier labels, count filters, one operator dashboard; no new admin endpoints | IMPLEMENTED; tests NOT EXECUTED |
| Administration design system | `administration.css` | Responsive layered 3D-style CSS illustration, expandable layers, reduced-motion fallback, accessible labels | IMPLEMENTED; browser NOT EXECUTED |
| Feature admission | `core/feature_access.py`, `auth/account_policy.py` | Unknown private APIs default to Kite admission; feature-specific media route protected | CODE REVIEW; full route audit pending |
| Configuration delegation | `auth/configuration_policy.py`, `AccessEditor.tsx` | Own/resource-scoped create/update/test/recipients; raw reveal prohibited | CODE REVIEW; action-by-action runtime pending |
| User workspace navigation | `WorkspaceRouter.tsx`, `WorkspaceChooser.tsx` | Both grants and visibility gate mounting; workspace links do not create grants | CODE REVIEW |
| Profile, preferences, sessions | `ProfileMenu.tsx`, `AccountMenu.tsx` | Existing profile/settings surfaces remain; account tier surfaced in Stellar hub | PARTIAL REVIEW |
| Media-only Basic | `media.py`, `RadioWorkspace.tsx`, `TvWorkspace.tsx` | Finite media-only cookies and feature recheck; opaque/sandboxed player preserved | CODE REVIEW; playback NOT EXECUTED |
| Broker keys / assignments | `admin_connections.py`, `configuration_policy.py`, Kite accounts | Central writes retain account locks, detachability, expected timestamps and actor identity | CODE REVIEW; credentials NOT MODIFIED |
| Integrations / Telegram | `CentralIntegrations.tsx`, `admin_connections.py` | Existing administrator-managed bot/destinations retained; no new credential reveal | PARTIAL REVIEW |
| PR/release controls | `PullRequestReportPane.tsx`, PR #556 | Separate draft change; no join, merge or inferred production approval | NOT MERGED |
| Trading authorization / risk | `core/capital_permission.py`, `services/release_entry_authority.py` | Must remain fail-closed, separate from account tier/graphical UX | NOT CHANGED; deeper review pending |
| Signals, market feeds, options, replay | Kite runtime / engines / data-lake artifacts | No strategy assumptions or trading behavior changed by this design slice | NOT AUDITED in this pass |
| Mobile / a11y / performance | admin responsive CSS + regression source | Need 320/390/768/1440 renders, keyboard/screen-reader, latency and WebView tests | NOT EXECUTED |
| Backup/restore / audit log | account audit tables; operational backups | Do not mark production ready without isolated restoration and immutable evidence | NOT EXECUTED |
| Secrets / key lifecycle | broker stores + config policy | Encrypted-at-rest storage and reveal/access separation require targeted penetration tests | PARTIAL REVIEW |
| Release/publication | existing supervisor/publisher | Backend schema/endpoint changes require a controlled backend-inclusive release, not frontend-only promotion | NOT DEPLOYED |

## 3. Required admin and user journey tests

1. Create Basic; inspect backend feature/policy rows; verify Kite direct URL,
   API, WebSocket and media cross-origin leakage are blocked; verify Echo/Space.
2. Create Pro; verify Kite, Echo/Space and no delegated settings modification.
3. Create Pro+; verify own-scoped settings modifications work, cross-tenant
   writes/reveal/merge remain denied, and global safety never follows tier.
4. Admin: create/suspend/reactivate/edit every tier; verify concurrent revision
   conflict, session revocation, audit outbox, no second administrator.
5. Admin: broker assignment with active positions, credential rotation, provider
   2FA, remove/restore constraints and delegated ownership boundaries.
6. User: refresh/expired/revoked JWT, direct URL, back navigation, simulation,
   WebSocket, logout all devices, password change and browser storage.
7. Media: full-screen/PiP, channel guide, buffering, sleep timer, radio
   playback, microphone/network restrictions and expired/revoked media cookie.
8. UI: all themes at 320–1440px, touch/keyboard/focus, reduced motion, high
   contrast, empty/error/loading states, assistive technology and perceived
   responsiveness. Visual 3D must not obstruct primary admin tasks.
9. Operations: rate limits, logs, alerting, backup and isolated restore,
   independent review, rollback and source/backend compatibility.

## 4. Priority architectural findings

**A — Conditional high-severity auth boundary (mitigated in draft):**
`core/auth.py` previously recognized a `*.trycloudflare.com` Host for the
anonymous nonproduction identity while proxy-to-backend TCP traffic may appear
as loopback. This change requires both loopback Host and loopback Origin for anonymous
development access (mutation and WebSocket origins). An explicit
remote-development override still exists and must remain disabled;
a proxy that rewrites public Host to localhost requires its own separate
verified ingress/auth check. Validate the real public request path.

**B — Tier persistence model:** do not introduce a redundant `tier` privilege
column without a migration and entitlement precedence. A grant change
immediately changes the observed tier; ambiguous accounts are custom.

**C — Sensitive configuration:** Pro+ default changes only owned broker
connection metadata and recipient settings. Revealing API secrets, issuing
broker access tokens and sharing global integration credentials requires
separate scoped authorization. No new reveal surface is introduced.

**D — Usability:** create-user formerly required individually constructing
feature/configuration grants; the preset cards simplify the common path
without hiding the granular editor. Admin can switch dimensionally layered
illustrations on/off and filter the live directory by server-certified tiers.

**E — Execution coupling:** feature admission and risk/broker authority must
remain independent. A media or UI account tier is never a strategy or
execution approval.

## 5. Planned follow-on work (not yet implemented)

- Session/device-security refresh rotation and server-controlled recovery;
  multi-factor administrator reauthentication and scoped destructive approval.
- Broader authorization matrix for every API path, stream and media endpoint,
  including exact negative tests and cross-tenant probes.
- Provider credential lifecycle: secret masking, rotation, audit, source-bound
  challenge, expiry and ownership transfer without unsafe detachment.
- Unified account-access detail inspector with historical grants and decision
  explanations; robust search, keyboard and offline behavior.
- Production visual regression, 3D frame-rate/accessibility measurement and
  mobile radio/TV acceptance on actual devices.
- Repository-level test execution, CI diagnosis and independent operator
  review before any merge and backend-inclusive deployment.

## 6. Delivery constraints

No real account, broker, token, policy row, strategy, order, position, or
deployment was modified by this PR. Existing granted users retain their
grants and identities. No database change is made by the tier view.

The original source-only pass could not execute tests. Section 8 records the
subsequent local validation and supersedes the earlier NOT EXECUTED labels only
for the named suites/scenarios. Real-device media playback, live broker tests,
backup restoration and independent release verification remain **UNVERIFIED**.
This PR remains draft; passing local tests does not authorize a release.

## 7. Follow-up technical debt and failure modes

- **N+1 policy reads:** the administrator directory and login-account list
  resolve independent user policies per row. Measure cost at scale and migrate
  to transactional batch snapshot reads without mixing revisions.
- **Reverse proxy canonical host:** if an external proxy rewrites the public
  Host to `localhost`, the backend cannot distinguish the public audience
  using peer/Host alone. Ingress must enforce bearer auth and strip untrusted
  identity headers. The explicit `STERLING_DEV_AUTH_ALLOW_REMOTE` override
  bypasses loopback checks and must never be enabled for published instances.
- **Tier label reconciliation:** if the API is older than this branch or a
  policy snapshot is absent, the UI shows **Tier unverified** rather than
  guessing a plan. A custom set of actual grants displays
  **Custom / restricted**.
- **3D interaction:** use the CSS transform-only model as progressive
  enhancement. A future true WebGL/GLTF asset must be optional, inert for
  authorization, bounded in memory/GPU work, accessible, lazy and disabled
  for reduced-motion or low-power devices.


## 8. Local continuation: verified gaps and executable evidence

Reviewed draft head `5a3d1d73810125af4661102de473b1a9a94b8cba`, then
integrated main `bc8e2fb882ef0f9407eb80fbeb9ce8a040f42635` in the feature
branch. This preserves PRs #560/#561 and resolves the pending-tracking-document
conflict by retaining main's records and the existing account-tier record.
PR #559 is the sole delivery target, draft and unmerged. No deployment.

### Findings fixed

| Finding | Evidence before fix | Resolution / regression |
|---|---|---|
| Anonymous development identity accepted absent/blank Host | Nine parametrized regressions failed for GET, POST and WebSocket checks with empty, whitespace or empty-bracket Host | Require a recognized loopback Host; missing network peer also fails closed. Valid signed bearer still works with absent Host. Existing explicit dev override and live-account refusal remain unchanged. |
| Tier shortcuts bypassed unsaved-editor navigation guard | Regression could leave a modified access editor without the existing discard dialog | Reuse `leave()` for shortcut navigation. Cancel preserves editor and filter; confirmed discard returns to overview and unmounts the draft. No permissions are submitted by filtering. |
| Selected tier filter was not exposed as a button state | Tier counters had no selected-state semantics | Add `aria-pressed` plus active border, keeping the existing select and counts. |
| Mobile administration section rail exceeded content width | Chromium at 320px measured 312px scroll width inside a 310px administration container | Bound the scrolling rail and remove negative inline margins on phones. No overflow in all eight final browser scenarios. |
| Expanded model clipped authority layers | Final screenshot review and Chromium containment regression showed Pro+ and ADMIN outside the hero at 1440px | Scale and translate the model within its illustration. Verify all layers in both collapsed and expanded states at every tested width/theme. |
| Initial onboarding test asserted before async navigation finished | Existing focused Vitest failed to find Basic template | Await the template; reset the shared draft guard during test teardown and exercise the actual confirmation provider. |

### Inspected flow and artifact evidence

- `core/auth.py`, `auth.py`, `operator_credentials.py` and `user_store.py`:
  authenticated context reloads the stored identity and token version. No tier
  JWT authority is introduced. SQL singleton constraints, password hashing,
  suspension and invalidation remain the existing mechanisms.
- `account_policy.py`, `configuration_policy.py`, `settings_capabilities.py`:
  feature admission and scoped configuration remain separate. Effective policy
  filters hidden/expired/ineligible configuration grants; descriptive tier
  does not replace `require_feature` or `require_configuration`.
- `sterling_users.py`, `admin_connections.py`, `AccessEditor.tsx` and
  `SterlingUsersPanel.tsx`: existing administration, atomic creation and
  revision conflicts remain the mutation path. `Administration.tsx` keeps
  server-certified labels; graphical selection cannot elevate permissions.
- `feature_access.py`, `media.py`, `WorkspaceRouter.tsx`: unknown private APIs
  retain default Kite admission, media cookies are finite and feature-bound,
  workspace visibility does not become a backend entitlement, and simulation
  cannot inherit live configuration. Existing WebSocket boundary tests pass.
- Existing credential regressions verify denied writes before provider lookup,
  tenant-scoped broker lookup, revocation during safety probes, Telegram token
  restrictions, reveal denial and separate merge rights. No provider call or
  real broker/credential change is required for these checks.

### Executed validation (integrated branch)

- **158 passed** across `test_account_policy.py`, `test_sterling_users.py`,
  `unit/test_auth_environment_hardening.py`, `test_configuration_policy.py`,
  `test_workspace_access.py`, `test_workspace_visibility.py`,
  `unit/test_auth_endpoint_hardening.py`, `unit/test_production_auth_boundary.py`
  and `unit/test_route_auth_coverage.py`. Uses disposable SQLite and synthetic
  credentials; not the entire backend suite.
- Added three production-auth HTTP journeys: administrator creates each tier,
  actual password login, `/auth/me`, private API admission, settings editing
  capability, denied user/admin-policy escalation, denied reveal/merge,
  radio/TV cookie issuance and document access over HTTPS, refresh, logout,
  revoked access/refresh tokens and revoked media cookies. Configuration action
  probes are synthetic adapters; actual credential adapters retain their
  existing mocked tests. No live provider exercised.
- **3,190 passed** in the complete frontend Vitest run; no exclusions.
- Application TypeScript and production Vite build passed. Vite reports an
  existing large-chunk warning; this is not a performance certification.
- **8 Playwright scenarios passed**, Chromium, Stellar and Stellar Dark at
  320/390/768/1440px. Real production build with intercepted APIs/WebSockets:
  keyboard layer toggle, collapsed/expanded layer containment, reduced motion, tier state/filtering, all templates,
  cancellation of unsaved creation and horizontal overflow. These do not prove
  backend behavior or radio/TV streaming. Browser-suite TypeScript passed.
- `git diff --check` passed. Test deprecation/jsdom diagnostics remain nonfatal.

### CI and tracking diagnosis

At inspected head `5a3d1d73810125af4661102de473b1a9a94b8cba`, six workflows
report failure. CI backend job `128456850624` and frontend type-check job
`128456850576` expose no steps. Their check annotations explicitly report:
account payment failure or spending limit prevented job startup. This is a
provider/account blocker, not evidence of failed application assertions.
It requires the repository owner's GitHub billing/spending settings; source
changes cannot repair it. New-head CI must be rechecked after publication.

No code-review-graph tools are exposed in this session; source inspection was
the fallback. Configured runtime Python exists, but no authenticated live
tracker binding is established in this checkout. The tracker listing returned
an empty checkout-local list, not verified live tracking. No item was saved;
`pending:account-tier-experience-20261107` remains pending, with its history.

### Remaining acceptance boundaries

Real-device radio/TV playback, fullscreen/PiP and network behavior; deployment
proxy canonical-Host behavior; production migration/load checks; isolated
backup restoration; and independent security/release review remain unverified.
The audit register is sampled coverage, not exhaustive inspection of every
strategy, route or artifact. Tier labels can reflect separately read policy
snapshots during a concurrent update; these labels are informational only and
all actions recheck their own durable policy. Existing N+1 read and ingress
risks in section 7 remain follow-up work. Draft/unmerged/undeployed; live broker
routing remains unauthorized.
