# Sterling account authority — principal trading-systems architecture audit
**Audit baseline:** `nageshmadaram/sterling` main at `e10dd395cfa1ce0f4722f6c1de8fe33db2fa7d17`, 7 November 2026.
**Implementation:** isolated draft branch `feat/account-tiers-admin-experience-20261107`.
**Evidence level:** source inspection and proposed synthetic tests, **NOT** a complete runtime/security certification.
**Hard operational posture:** live-entry authorization is not granted; never merge or deploy from this report alone; do not remove SHADOW, risk gates, execution-control protections or broker ownership checks.

## 1. Scope and completeness

The baseline recursive Git tree returned **4,961 file blobs**, including 43 backend API endpoint Python paths (one `__init__`), 310 backend service Python files, 253 engine Python files, 515 frontend TSX files, 386 frontend test/spec files, 806 backend test Python files, and 1,068 archived evidence files. These inventory counts overlap by category and are **not** test coverage measurements.

This pass directly inspected key paths in authentication, user management, account-policy migration, scoped configuration, broker credential management, admin directory, workspace mounting, media document boundaries, login, token storage, profile, frontend application permissions, and published execution/risk architecture descriptions. The code-review-graph MCP required by `AGENTS.md` was not available in the connected tools. Source reads were the only viable fallback. **The other files and all live behaviors are not claimed audited.**

States:
- **SOURCE VERIFIED:** a relevant branch/base implementation was actually read and the described static behavior is present.
- **IMPLEMENTED / UNTESTED:** a change was committed to the isolated draft branch, but no build/test or runtime verification was possible.
- **UNKNOWN:** the full path, surrounding controls, deployment, or runner evidence was not independently checked.
- **NO-GO:** release/trading authority prohibited, regardless of what an account UI shows.

## 2. Authority model: identity is not entitlement

```text
                        Sterling signed identity / revocable session
                                         |
                   +---------------------+---------------------+
                   |                                           |
        SINGLE DESIGNATED ADMIN                         NON-ADMIN USER
        SQLite platform_admin                           user_account_tiers
        (unique immutable slot)                         Basic / Pro / Pro+
                   |                                           |
                   |                 explicit per-user durable feature grants
                   |                      Kite / Echo / Space
                   |                                           |
      admin-only cross-user                 distinct scoped configuration grants
      people, secret update,                 (Pro+ only, resource-scoped;
      access and integrations                  Pro = no changes; Basic = none)
                   |                                           |
                   +----------------+--------------------------+
                                    |
                          broker/account ownership
                                    |
                     entry authorization / risk authority
                                    |
                  durable execution-control + journal / broker
                                    |
                         LIVE ROUTING: NOT AUTHORIZED
```

The persisted technical identity role remains `admin|user`, preserving existing JWT, DB and role-dependent compatibility. The presentation/account tier is `admin|basic|pro|pro_plus` and is **read from SQLite on every authorization decision**, never trusted from JWT role text or browser preferences. All non-admin entitlements require both an eligible tier and a separately enabled feature/configuration grant.

| Capability | Admin | Basic | Pro | Pro+ |
|---|---|---|---|---|
| Authenticate and maintain own profile | Yes | Yes | Yes | Yes |
| Echo (Radio), Space (TV) | Explicit grants | Explicitly granted by default to *new* Basic users; revocable | Admin grant | Admin grant |
| Kite workspace | Separate active feature grant | **Hard deny** | Admin grant | Admin grant |
| Configuration *view* | Admin, excluding hidden safety/credential-only operations | Denied | Explicitly visible section | Explicitly visible section |
| Create/update own assigned broker/integration settings | Admin only for global ops; separate safety gates | Denied | Denied | Only explicitly delegated action/resource; MFA where required |
| Raw saved-secret reveal | Legacy path prohibited; dedicated token flow requires MFA | Denied | Denied | Only dedicated, owner-bound MFA flow where permitted |
| Manage other users, grants, broker assignments, system bot or shared GitHub | Sole admin | Denied | Denied | Denied |
| Merge PRs or publish releases | Distinct release review required | Denied | Denied | Denied |
| Live order submission | **NO-GO** absent separate execution authorization | **NO-GO** | **NO-GO** | **NO-GO** |

**Migration behavior:** Existing non-admin users with configuration action grants backfill to Pro+, while other existing non-admin users backfill to Pro. This preserves previously administered editing rights rather than silently stripping them. Newly created login accounts default to Basic and grant only media. An administrator downgrade removes incompatible action grants and Basic Kite access in the same transaction and bumps `token_version`. Broker records and protective exits are preserved, not deleted.

**Unknown migration issue:** Historical identities created outside the current admin API may lack a tier row; an explicit compatibility fallback currently preserves their original independent grant checks. A later migration should enroll every such identity and remove the fallback after backward-compatibility fixtures are updated. Until then, the default-deny condition must be verified for every legacy account and script-created identity before rollout.

## 3. End-to-end flow inventory and red-team findings

| Flow / artifact | Principal components / guard | Source findings | State / next evidence |
|---|---|---|---|
| A01 Administrator bootstrap | `auth/user_store.py`, `auth/account_policy.py` | Designated `default` identity, Argon2id password, singleton DB slot, triggers protect role/delete/transfer. No guessed password seed. | SOURCE VERIFIED; test restore, damaged DB recovery, external login |
| A02 Password login | `endpoints/auth.py`, `core/rate_limit.py` | Rate-limited, dummy hash on missing users, signed JWT response. | SOURCE VERIFIED; rate-limit/load audit not executed |
| A03 Telegram sign-in | `endpoints/auth.py`, `notifications/telegram_webapp_auth.py` | Signed Telegram login yields same session type. | PARTIAL; replay and user-mapping proof UNKNOWN |
| A04 JWT authorization | `core/auth.py`, `core/tokens.py` | Production only signed access token; issuer/algorithm/exp/role and `token_version` checked, user active checked. | SOURCE VERIFIED; secret rotation and key recovery UNKNOWN |
| A05 Development identity | `core/auth.py` | Loopback restrictions, host/origin protection and live-broker anonymous denial. | SOURCE VERIFIED; tunnel/proxy deployment configuration UNKNOWN |
| A06 Refresh/remember/logout | `endpoints/auth.py`, `core/tokens.py`, `frontend/src/utils/auth.ts` | Access default 10m, refresh 24h, remembered refresh 30d with expiration; logout bumps version. Browser stores both JWTs in session storage, optionally local storage. | **P1 residual risk:** bearer token exposure to XSS; migrate via HttpOnly rotating device sessions separately |
| A07 Admin user lifecycle | `endpoints/sterling_users.py`, `auth/operator_credentials.py` | Durable add/edit/suspend, CAS token-version update and audit; suspend invalidates sessions and does not detach protective broker positions. | SOURCE VERIFIED + tier code IMPLEMENTED/UNTESTED |
| A08 Singleton admin & cross-user roles | `platform_admin` SQL triggers, `configuration_access.py` | No second admin, account types cannot impersonate admin. | SOURCE VERIFIED; direct SQL bypass/recovery tests not executed |
| A09 Tier management | `user_account_tiers`, `operator_credentials.py`, admin Access UI | Basic/Pro/Pro+ persisted separately from role; downgrade revokes grants; admin only. | IMPLEMENTED / UNTESTED |
| A10 Workspace grant editor | `account_policy.set_features`, `AccessEditor.tsx` | Explicit Kite/TV/Radio booleans, CAS revision, audit/outbox. Basic Kite denied in policy, DB triggers and UI. | IMPLEMENTED / UNTESTED; race tests required |
| A11 Bulk workspace mutation | `admin_connections.bulk_access` | Transactional multi-user grants with per-target revision; new Basic Kite preflight before mutation. | IMPLEMENTED / UNTESTED |
| A12 Access requests | `auth/access_requests.py`, settings routes | Request, pending approval/rejection, revision update and audit; Basic Kite requests and old approvals now denied. | IMPLEMENTED / UNTESTED |
| A13 Workspace router & direct URL | `WorkspaceRouter.tsx`, `feature_access.py` | Lazy mount and client visibility checks; backend feature gates remain authoritative. Basic never mounts Kite even with stale feature bit. | IMPLEMENTED / UNTESTED; direct `/kite` browser test pending |
| A14 Pro/Pro+ scoped setting rights | `auth/configuration_policy.py`, `configuration_access.py` | Edit actions require admin/Pro+ and explicit resource/action; no raw reveal via legacy action. Pro can view only selected sections without write grants. | IMPLEMENTED / UNTESTED; full route inventory needed |
| A15 Broker creation & assignment | `admin_connections.py`, `kite.py`, `execution_identity_lock` | Admin-only cross-user CRUD and assignment; per-owner edit, version guards and detachment preflight. | SOURCE VERIFIED for adapters; concurrency/worker-state tests UNKNOWN |
| A16 Broker key/secret storage | `admin_connections.py`, exchange account store, `core/security.py` | Admin writes API keys and secrets, client API uses masked response; raw legacy reveal remains forbidden. | PARTIAL; key rotations, log redaction and backup encryption UNKNOWN |
| A17 Broker session token MFA | `kite.py` `_owner_token_account`, `token_reveal_mfa` | Prior flow checked ownership/MFA but not Pro vs Pro+; new tier admission blocks Basic/Pro before touching account store. | **Finding resolved in draft / untested**; MFA abuse/rate tests pending |
| A18 User broker login credentials | `kite_login_credentials.py`, admin broker login adapter | Persisted encrypted opt-in login details and owner binding. | PARTIAL; TOTP/token lifecycle and rotation UNKNOWN |
| A19 Telegram channel/recipients | `kite_telegram.py`, `admin_connections.py`, system bot | User-scoped destinations vs admin system bot; separate recipient grants, redaction and rate concerns. | PARTIAL; send/retry/dedup live verification UNKNOWN |
| A20 GitHub integration | `pull_request_report.py`, `github_delivery.py`, admin GitHub UI | Shared admin-managed app; non-admin view requires integration visibility; PR merge admin-only and SHA-pinned. | PARTIAL; PR #556 release-control separate and draft |
| A21 Profile/self-service security | `endpoints/profile.py`, `ProfileMenu.tsx` | Own display name/photo, security edits, token revocation; UI now displays server-authoritative tier. | IMPLEMENTED / UNTESTED |
| A22 Protected media document | `endpoints/media.py`, `media_document_store.py` | 10-minute, per-feature HttpOnly media-only cookie; DB user active, version, feature grant checked on document; iframe sandbox CSP; broker bearer never passed to media frame. | SOURCE VERIFIED; direct gateway HTTP recheck P1 |
| A23 Radio/Echo playback | `RadioWorkspace.tsx`, backend media template | Opaque frame and transport separation. | PARTIAL; station selection, EPG/audio/touch/playback device QA UNKNOWN |
| A24 TV/Space playback | `TvWorkspace.tsx`, backend media template | Opaque frame, restricted documents and media-specific cookies. | PARTIAL; autoplay/codec/EPG/cleanup QA UNKNOWN |
| A25 Media gateway | `scripts/serve_frontend.mjs`, `frontend/nginx.conf` | Document paths proxied separately, static assets public but no bearer credentials embedded. | PARTIAL; end-to-end Cloudflare and direct-origin checks UNKNOWN |
| A26 Simulation/tenant separation | `core/auth.py` simulation deny rules, workspace stores | Simulation identity scoped to its owner; global writes and broker login paths blocked. | PARTIAL; tenant-ID fuzzing, WebSocket subscriptions UNKNOWN |
| A27 WebSocket/SSE data channels | `endpoints/stream.py`, feature gates | Existing auth/revalidation logic requires dedicated permission checks. | UNKNOWN across all channels; no smoke/load tests |
| A28 Order-entry eligibility | `feature_access.py`, `release_entry_authority.py`, `capital_permission.py` | Tier alone is not an entry grant; live entry depends on safety and operational authorization. | **NO-GO**; source not independently certified |
| A29 Risk engine & capital | `docs/architecture/RISK_AUTHORITY.md`, risk modules | Documented health/identity/session/capital/unresolved-order gates. | SPECIFICATION reviewed, actual enforcement across engines UNKNOWN |
| A30 Canonical ExecutionService/journal | `docs/architecture/EXECUTION_AUTHORITY.md`, trading engines | Single broker submission authority and UNKNOWN-order reconciliation are required invariants; published spec includes open migration targets. | **NO-GO**; all 253 engine Python files not inspected |
| A31 Secret rotation, backup/restore | Encryption/service config/DB, published evidence | No separate isolated restore or secret-rotation proof obtained. | UNKNOWN; hard release blocker |
| A32 CI, release approval, deployment & Cloudflare | release workflow/delivery probes and PR #556 | Build SHA, running backend, served origins and independent review require separate evidence; no dashboard checkbox authorizes merge/deploy. | **NO-GO** for this branch |
| A33 Mobile, accessibility & layout | Admin directory, tier studio, SVG topology, MediaDeck | CSS responsive SVG/isometric styling uses native controls and reduced motion; source-level no WebGL cost. | IMPLEMENTED / UNTESTED; device testing needed |
| A34 Notification/push/security telemetry | Push endpoints, operator audit, Telegram | Cross-tenant and secret protection require endpoint-by-endpoint testing. | UNKNOWN |
| A35 Error handling/SSRF/dependencies/cloud costs | API/remote integrations/ops/gateway | Not re-certified during this scoped review. | UNKNOWN |

No finding above constitutes a claim that a user, strategy, or deployment is profitable or certified.

## 4. Failure-mode register (ranked)

| ID | Severity | Concrete failure mode | Mitigation / release proof |
|---|---|---|---|
| F01 | P1 | Basic receives Kite through an alternative writer or stale access request | Policy masking, SQL insert/update guards, bulk preflight, request/approval rejection. Test all four entry points with two active identities; no broker effects. |
| F02 | P1 | Downgrade leaves dormant Pro+ grants that revive on upgrade | Same-transaction revocation and SQL downgrade triggers; test raw SQL, stale revisions, token versions and historical audit. |
| F03 | P1 | Pro views broker token through MFA enrollment/reveal | Gate owner-token account resolution to Admin/Pro+ *before broker lookup*, retaining MFA, ownership and risk checks. |
| F04 | P1 | Account tier assumed to authorize trading | Separate feature grants, account ownership, durable entry/risk/kill-switch; keep live routing blocked. |
| F05 | P1 | Browser XSS steals persisted access/refresh tokens | Distinct auth migration: HttpOnly Secure SameSite refresh/device cookie, CSRF defense, rotation, device revocation, short-lived in-memory access. Current change does **not** fix this. |
| F06 | P1 | Out-of-date backend accepts UI tier while enforcing old authorization | This PR changes backend schema and API contracts: no frontend-only publication; require schema backup, backend roll-forward and client compatibility proof. |
| F07 | P1 | Legacy direct media URL bypasses workspace launcher | Verify both gateway and backend document auth, expired/revoked cookies, cross-feature cookies, direct `/tv` and `/radio` entry. |
| F08 | P1 | Configuration route fails to check action/resource/tenant | Systematically enumerate all writes, verify scoped grants and admin-only/global boundary, add HTTP contract tests per route. |
| F09 | P1 | Existing user has no explicit tier after legacy creation | Inventory/migrate all users (including custom scripts); close compatibility fallback only after tests and owner approval. |
| F10 | P1 | Existing open position loses protective exit when login suspended | Prove suspension revokes entry/UI sessions **without** killing TSL/SL/TP and reconciliation workers. |
| F11 | P1 | Browser/mobile stale policy continues displaying prohibited workspace | Verify policy query invalidation, token_version refresh and backend refusal after downgrade/disable. |
| F12 | P1 | Secrets or MFA enrollment leak through admin audit, logs or screenshots | Structured redaction, encrypted rotation/recovery, no raw secrets in responses or test artifacts. |
| F13 | P2 | 3D styling harms device performance, motion sensitivity or accessibility | CSS/SVG only; no render loop, external model loader, or WebGL in trade-critical paths. Tab, screen reader, low-end phone and reduced-motion QA. |
| F14 | P2 | Displaying a policy topology creates false approval confidence | All graph statuses labeled observed/unknown; execution marked NO-GO independently, no merge/deploy action. |

Severity indicates potential consequence, not proof that exploitation occurred.

## 5. Focused architecture redesign delivered on draft branch

| Surface | Changes |
|---|---|
| Existing **Administration** | Interactive four-type entitlement observatory (single Admin, Pro+, Pro, Basic); one-click tier filtering and labeled directory entries. |
| **Add/Edit account** | Native keyboard-accessible three-option 3D/isometric tier selector with inline consequences. Basic initially receives Echo+Space only, never Kite. |
| Existing **Access** editor | Separate tier selector with explicit revocation confirmation; independent workspace toggles and delegated action editor. |
| **Permission topology** | Interactive SVG explanation from identity → tier → feature grants → scoped settings → independent execution safeguards, with live policy revision and grant inspection. |
| **Profile and Account menu** | Tier label from a server-authenticated profile response, rather than arbitrary client display preference. |
| **Direct routing** | Basic cannot open Kite or submit a Kite access request merely by typing its URL; backend refuses it too. |
| **Backend authority** | Additive SQLite table/triggers; audit/outbox, existing session revocation, scoped configuration delegation and feature grants retained. |

This is **perspective-based CSS and an SVG model**, not true mesh-based/WebGL 3D. A full mesh renderer requires a separate design/security/performance experiment and must not be loaded by any trading engine or critical route. Dynamic 3D risk diagrams must never convey fictional market forecasts, successful risk checks, or live positions.

## 6. Required acceptance matrix before leaving draft

| Scenario | Actor / route | Expected | Proof needed |
|---|---|---|---|
| T01 Basic login | New account → `/radio`, `/tv` | Both open if explicitly granted | Browser + authenticated direct-document request |
| T02 Basic forbidden Kite | `/kite`, `/api/v1/kite/...`, access request | 403/denied, no Kite runtime mount | HTTP/browser unit + websocket |
| T03 Pro viewing | Admin enables Kite/Radio/TV | Only enabled visible workspaces; no edit grants | Browser/API comparison |
| T04 Pro token protection | Pro with owned broker & visible settings | MFA/token reveal never progresses to account lookup | Synthetic test + endpoint integration |
| T05 Pro+ editing | Admin delegates own-scope broker/integrations action | Only that action and resource succeeds, others 403 | Contract tests |
| T06 Pro+ downgrade | Admin sets Basic/Pro | Tokens revoked, action grants removed, Kite disabled, brokers retained | SQLite transaction + HTTP session tests |
| T07 Invalid partial mutation | Malformed tier/feature/grant, stale CAS | 409/422 and transaction unchanged | Negative tests |
| T08 Admin singleton | New/promotion/SQL attempted second admin | DB/service refuse; existing designated admin retained | DB migration/trigger tests |
| T09 Admin credential lifecycle | Create, mask, rotate, revoke broker integration keys | No raw secret leak; no unsafe detach; audit actor present | Synthetic provider + logs |
| T10 Media isolation | Expired, cross-feature, revoked HttpOnly cookie | Forbidden without valid active owner and feature | Raw HTTP gateway + iframe tests |
| T11 Simulation | Any global/live broker operation | Forbidden; protective exits still function | Simulation HTTP and canonical worker tests |
| T12 Client/cache | Tier change during active sessions and profile editing | Invalidated JWT, policy and UI recheck; no data remains visible | Two browsers / mobile |
| T13 UX | Keyboard, 320–1440px, contrast, reduced motion | No overflow/trap; tier selection is understandable | Playwright + axe + actual phone |
| T14 Rollback | Back up schema, run migration, restore isolated copy | Rows, grants, journal and broker bindings preserved | Signed backup/restore evidence |
| T15 Independent review | Current head + test evidence | Reviewer explicitly approves only this code slice, not live routing | Signed decision bound to SHA |

**None of these tests are claimed executed in this GitHub-source-only session.** Added test code is not equivalent to passing tests.

## 7. Prioritized continuation

1. **P0 release containment:** retain this PR draft and separate it from PR #556. No merge, backend migration, trading action or Cloudflare promotion without explicit evidence.
2. **P1 test and schema review:** run focused pytest for auth/tier/role/credential tests, Vitest for permission UIs, TypeScript, production build, and browser tests against a disposable database. Fix actual failures rather than bypassing checks.
3. **P1 security review:** complete every admin/user HTTP + SSE/WS permission matrix, cross-tenant tests and broker token MFA challenges.
4. **P1 operator evidence:** obtain backup and isolated-restore proof before migrating a persistent SQLite schema; test currently connected Kite users, open-position protective workers and session revocation.
5. **P2 session hardening:** design token/device-session migration with CSRF, rotation, revocation and recovery; do not combine with initial tier rollout.
6. **P2 media acceptance:** physical phone and streaming channel tests, media cookie expiry, Echo/Space player health, display-theme contrast.
7. **P2 graphical enrichment:** separately assess a reduced-motion-first, performance-budgeted 3D model only where interactive navigation adds value; preserve GPU-independent UI and no dependency on market execution.

## 8. Exact delivery boundary

Code has been changed **only on the isolated feature branch**. No deployed backend, live database migration, verified running UI, release build, GitHub runner success, mobile acceptance, backup restore or independent review is established. Pro/Basic users do **not** exist as validated production tiers merely because their source code was committed. Broker execution stays unauthorized and safety controls are unchanged. The live KITE To-do runtime and repository code-review-graph tool were unavailable; a durable pending tracking record and PR description are used instead.
