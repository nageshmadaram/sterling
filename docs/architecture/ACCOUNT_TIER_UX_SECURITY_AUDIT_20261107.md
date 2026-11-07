# Sterling account architecture and UI/UX audit — 7 November 2026

Status: **design and source audit; draft implementation; not production certified**.
Baseline inspected: `main e10dd395cfa1ce0f4722f6c1de8fe33db2fa7d17`.
A separate account-tier backend branch was observed changing concurrently.
This visual design branch does **not** ship its migration, so do not merge
or promote the UI independently. The repo's code-review-graph tools, live
operator runtime, browser and test execution were not accessible here;
focused source reads and GitHub metadata were used.

## 1. Authority is not a design preference

Maintain two distinct dimensions:

1. **Identity / business tier**: exactly one designated Administrator;
   Sterling Basic; Sterling Pro; Sterling Pro+.
2. **Effective capabilities**: user active status, durable entitlement revision,
   `kite`/`radio`/`tv` grants, chooser visibility, configuration section,
   action, tenant/resource scope, expiry, safety gates, broker binding, and
   independent operational approval.

An account tier is *not* a global permission and never bypasses broker risk
admission. UI filtering, tier badges, optimistic state, preference storage,
CSS-hidden components and client-side labels are not authorization controls.

| Identity | Workspace policy | Configuration policy | Never implied |
|---|---|---|---|
| Administrator | Existing singleton owner; still uses explicit server grants and tenant scopes | Platform-wide management through existing administrator endpoints | Safety-gate removal, secret reveal without validated challenge, live-trading approval |
| Sterling Basic | Echo/Space only; server denies Kite even if an old row says enabled | No delegated credential/configuration writes | Kite, PR merge, broker authentication, global admin |
| Sterling Pro | Only enabled workspaces explicitly granted by administrator | View/research access; configuration modification withheld | Trading approval, edit privileges or secret access from tier name |
| Sterling Pro+ | Explicit enabled workspaces, independently revocable | Eligible for individually scoped action grants; cannot infer grants from tier | Other tenants, shared secrets, global admin, production approval |

**Migration rule**: preserve existing identities, account IDs and durable grants.
A new tier must not silently upgrade a legacy user. Unknown tier fields remain
unclassified until a compatible backend returns authoritative data. A legacy
Pro-classified account may retain effective grants only according to the
server's explicit migration policy; UI must not infer either downgrade or
promotion. Default new Basic UX grants radio and TV, not Kite.

## 2. Source-grounded audit by artifact and user journey

Legend: **existing** = inspected implementation at baseline;
**gap** = work still required or cannot be certified; **new UI** = source
added in this draft branch. No item below implies a verified runtime flow.

| Artifact / user journey | Existing evidence | Architectural finding / next acceptance |
|---|---|---|
| Admin identity bootstrap | `user_store.py`, `account_policy.py` | Unique designated admin and SQLite triggers exist; exercise import/restore/split-brain recovery |
| Admin sign-in and token invalidation | `auth.py`, `core/auth.py` | JWT version checks and Argon2id exist; test revoked and expired sessions across HTTP and streams |
| Admin account CRUD | `sterling_users.py`, `operator_credentials.py` | Atomic user writes and audit outbox; tier migration integration must use same transaction |
| Admin create Basic | `SterlingUsersPanel.tsx`, new UI | Radio/TV preset, Kite unavailable; validate server-side rejection of Kite and editing |
| Admin create Pro | New UI, tier backend dependency | No implicit workspace grants; explicit authorization and durable revision required |
| Admin create Pro+ | New UI, tier backend dependency | Tier enables eligibility only; scoped action grants still independently explicit |
| Admin upgrade/downgrade | `UserEdit` and tier backend dependency | Concurrent edits require CAS/version check; revoke now-ineligible actions atomically |
| Suspend/reactivate | `operator_credentials.py` | Active-session revocation; preserve protective position workers; reactivation must not auto-regrant access |
| Admin bulk access | `admin_connections.py`, `Administration.tsx` | New UI excludes admin from bulk selection; backend still must recheck tier and revision |
| Admin access requests | `AccessRequests.tsx`, access request service | Test denial, expiry, race with suspension and stale grant revisions |
| Admin visibility settings | `AccessEditor.tsx`, `account_policy.py` | Chooser visibility remains presentation state; never an authorization source |
| Admin grant scopes | `configuration_policy.py` | Positive grants scoped by resource/action/expiry; saved-secret reveal denied pending MFA challenge |
| Admin GitHub shared App | `GitHubConnections.tsx`, GitHub service | Viewing delegated separately; merge preview/admin ownership, policies and SHA checks remain required |
| Admin broker create/replace | `admin_connections.py` | Credential replacement requires detachability and account lock; no raw keys in UI logs |
| Admin broker reassign | `admin_connections.py` | Source/target account locks and race checks; rehearse active-position refusal |
| Admin broker deletion | `admin_connections.py` | Test live position and subscription teardown guard; no deletion merely due to tier downgrade |
| Admin Telegram system bot | `CentralIntegrations.tsx`, system bot | Shared config remains admin-only; avoid displaying token or chat ID beyond scoped mask |
| Admin per-user alert recipient | `admin_connections.py` | Validate chat ownership and test-delivery errors; avoid stale backlog on reconnect |
| Admin login activity | `Administration.tsx`, `login_activity.py` | Device/IP data is sensitive; tighten retention/visibility and test offline/online semantics |
| Admin account avatar/photo | `profile.py`, Administration | Keep circular crop and responsive layout; bound uploaded size and image failures |
| Admin UI hierarchy | `Administration.tsx`, `administration.css` | Existing tabs/details reused; add visual architecture, tier filters and explicit policy states |
| Admin access topology | **new** `AccessTopology.tsx` + CSS | Interactive filtering; optional CSS 3D; numerical labels from API, unknown metadata explicit |
| Admin release control | PR #556 (separate draft) | Reuse existing PR page; no implied merge/deploy/trade authorization |
| Basic login and workspace switch | `LoginGate.tsx`, `WorkspaceRouter.tsx` | Enforce media-only on API and direct URL/iframe; show Echo and Space only |
| Basic Echo radio | `RadioWorkspace.tsx`, media router | Verify streaming, back navigation, auto resume, keyboard/screen readers, stopped-stream fallback |
| Basic Space TV | `TvWorkspace.tsx`, media router | Verify media player state cleanup, EPG, overlays, screen orientation and touch |
| Basic direct Kite URL | `feature_access.py`, workspace routes | Must return 403 even if deep-linked, cached or spoofed in browser |
| Pro KITE read/research | `feature_access.py`, strategy/read APIs | Explicit Kite grant only; execution endpoints require additional independent safety decisions |
| Pro account editing | `configuration_policy.py` | No Pro configuration writes even if older grants exist; server must enforce |
| Pro+ scoped config editing | `configuration_policy.py` | Check action + target/resource + expiry on every request; no cross-tenant grant |
| Pro+ broker credentials | `kite.py`, central connections | No reveal merely because Pro+; conditional MFA-bound reveal unavailable |
| Simulation isolation | `core/auth.py`, simulation rules | Blocks global/broker/auth writes; reenforce on all new tier-management routes |
| Trading safety | `release_entry_authority.py`, risk gates | Keep global live entry off; SHA/role presentation never approves actual orders |
| API token persistence | `utils/auth.ts`, `core/tokens.py` | Review refresh-device design, browser storage and logout-all behavior separately |
| Login errors and anti-enumeration | `auth.py`, rate limits | Preserve generic credential failures; test timing and bounded login/refresh attempts |
| Backend policy availability | `account_policy.py`, `configuration_policy.py` | Storage failures return denial, never default-grant |
| Direct HTML media access | `media.py`, `scripts/serve_frontend.mjs`, `frontend/nginx.conf` | Check gateway access for direct media URLs, not only React navigation |
| Realtime endpoints | `stream.py`, subscriptions | Exercise expired grants during active subscription and event-stream reconnect |
| Frontend-backend version skew | publisher compatibility proof | Tier-aware creation must not silently omit the tier to accommodate an old backend |
| Site parity | local/dev/Cloudflare publisher | Compare exact frontend and backend contracts; UI source commit is not deployment receipt |
| Responsive / mobile | CSS media queries and planned Playwright | Audit 320/360/390/412/600/844/1440, touch targets and safe area |
| Accessibility | semantic buttons, reduced-motion CSS | WCAG keyboard, focus, reflow, zoom, screen reader, forced-colors evidence pending |
| Backup and restore | server user grants / identity DB | Isolated restore must retain singleton admin and revocation/version semantics |
| Independent review | GitHub PR and operations | Separate security + design review bound to exact head before deployment |

## 3. Visual-system decisions

### Alternative A: Flat administration tables only
Reliable and fast, but poor orientation when managing access across many users.

### Alternative B: Full WebGL/3D permission graph
Expensive on mobile, potential GPU/accessibility degradation, and visual state
could obscure authoritative entitlements. No trading workstation should depend
on a canvas to perform access management.

### Selected: semantic data view + progressive 3D depth
Use a **flat, searchable directory as the source of actionable controls**.
Add a perspective-rendered visual map of the single administrator and three
user tiers, with keyboard-operable buttons and accurate counts. Let users
flatten the scene, respect `prefers-reduced-motion`, and provide forced-color
fallbacks. The diagram changes only a local directory filter; no grant, token,
order, deployment or secret operation is wired to it.

The visual vocabulary should be extended across workspace launcher, Home,
Signals, Replay, Watchlist, Terminal, Echo, Space and account settings via
shared tokens and accessible data components. 3D illustrations should aid
orientation without introducing parallel control surfaces or duplicating
existing workspace navigation.

## 4. Remaining prioritized audit / acceptance plan

| Priority | Work | Risk / regression guard |
|---|---|---|
| P0 | Integrate server-enforced tier migration and atomic create/change/revoke | No Basic Kite; no Pro edit; Pro+ action still separately granted |
| P0 | Audit all HTTP/WebSocket/direct media transport entry points | No bypass of tier policy by URL, stale token or socket |
| P0 | Preserve independent risk, SHADOW, Greeks, live-entry and SAFE_MODE gates | No tier may enable broker live execution |
| P0 | Rerun auth, account, config, media, trading safety, restore tests | Fail closed on unavailable policy and mixed backend/frontend versions |
| P1 | Add browser matrix for admin, Basic, Pro and Pro+ at phone/desktop | Check keyboard/zoom/accessibility, race and stale privileges |
| P1 | Extend visual design into workspaces using shared tokens | No double workspace selectors or redundant left nav groups |
| P1 | Rehearse broker/API credential rotation and sensitive logging | No secrets in logs, previews, links or account directory |
| P1 | Real-device Echo/Space and signal-card visual acceptance | Media playback, focus, touch, stream cleanup |
| P2 | Enhanced optional 3D illustrations for user onboarding and research | Static fallback, resource budget and motion preferences |
| P2 | Cross-browser performance, code-split route and GPU profiling | No new blocking render dependency or idle media playback |

## 5. Verification boundaries

**Actually completed in this audit:** inspected core authorization, account
policy, admin connections, React administration, account creation, access
editor, initial-access controls, and baseline design spec at a specific main
commit; authored source changes and synthetic test source in an isolated branch.

**Not completed:** exhaustive review of all ~5,300 repository tree entries,
execution of frontend/backend tests, Browser/Playwright or real-phone checks,
backend tier migration verification, migration rehearsals, API credential
rotation, backup/restore, production access review, independent reviewer
signoff, merges or deployment.

Source-only statuses remain **UNVERIFIED** until independently exercised.
Existing broker execution remains **NO-GO** regardless of any visual account
role, tier or release metric.
