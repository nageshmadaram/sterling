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

This session uses GitHub source access only and could not execute the full
repo's Python tests, Vitest, TypeScript production build, Playwright,
mobile/media QA, live broker tests or independent release verification.
Those remain **UNVERIFIED**, and this PR must remain draft until tested.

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
