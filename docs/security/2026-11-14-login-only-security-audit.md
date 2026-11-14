# Sterling authentication boundary — code audit, 14 November 2026

## Objective and non-negotiable constraint

Only the sign-in document (`GET /login`) and the narrowly required authentication, liveness and signed external-callback APIs may be available without a Sterling session. All application pages, bundles, source maps, private response data, media players, account information, and streaming subscriptions must be server-authorized. No changes to trades, broker sessions, orders, positions, or safe-mode are authorized by this change.

**Browser limitation:** An authenticated user's Developer Tools can inspect every HTML/JavaScript byte, API response, WebSocket frame, and credential delivered to that user's device. Disabling inspection is not a security control. The enforceable property is that no secret or unauthorized tenant/role data is ever delivered to the client. Proprietary strategy internals and actual authorization decisions must remain on the server.

## Source audited

- Repository `nageshmadaram/sterling`, `main` at `5f3e27a80030bb36aa6a1c1d182d2666dbffec31`, 14 November 2026.
- Client: `frontend/index.html`, `src/App.tsx`, `src/components/auth/LoginGate.tsx`, `src/pages/WorkspaceRouter.tsx`, authentication/store utilities and WebSocket hooks.
- Gateway: `scripts/serve_frontend.mjs`, `scripts/serve_release_alias.mjs`, `scripts/public_static_asset.mjs`.
- Backend: `backend/main.py`, `backend/app/core/auth.py`, authentication, media, stream, Telegram and health handlers.
- Route declarations: `scripts/audit_authenticated_route_inventory.py` generates `docs/security/2026-11-14-route-inventory.csv`.

## Authorization model

```
Untrusted visitor
  |
  +--- GET /login --------------------------> public minimal sign-in HTML + QR helper
  +--- POST /api/v1/auth/login ------------> password -> short-lived MFA challenge
  +--- POST /api/v1/auth/mfa/* ------------> challenge + TOTP/recovery proof
  |                                             |
  |                                  backend-issued access/refresh tokens
  |                                             |
  |                              HttpOnly navigation-only cookie
  |                                             |
  +--- GET /, /kite, /radio, /tv, etc ------> gateway checks /api/v1/auth/me
  |                                             |
  |                                             +--- valid: private SPA + assets
  |                                             +--- invalid: /login redirect
  |
  +--- GET /assets/*, /manifest.json, etc -> gateway checks /api/v1/auth/me
  |                                             |
  |                                             +--- valid: private, no-store
  |                                             +--- invalid: 404
  |
  +--- API /api/v1/private/* --------------> existing Bearer JWT + per-route RBAC
  |                                             |
  |                                             +--- invalid/unauthorized: 401/403
  |
  +--- WS /api/v1/stream/ws ---------------> navigation or Bearer proof at handshake
                                                + backend first-frame JWT verification
                                                + backend ongoing revocation checks
```

The navigation cookie **does not authorize trading APIs**. API and WebSocket endpoint authorization remains backend-controlled. Untrusted `X-User-Id` and other client identity headers are discarded by the gateway; backend production auth rejects anonymous development-identity fallback.

## Route classification and implementation

| Surface | Anonymous handling | Signed-in handling | Notes |
|---|---|---|---|
| `/login` | 200, minimal sign-in document | 200, sign-in document | No app bootstrap or workspace chunks |
| `/`, `/hub`, `/kite`, `/tv`, `/radio`, `/administration`, `/github`, other extensionless SPA paths | 302 to `/login?next=...` | Session verified before serving app HTML | Invalid `next` destinations rejected client-side |
| `/index.html`, `/assets/*`, `/sw.js`, `/manifest.json`, `/sterling-build.json`, `/sterling-changelog.json`, other static files | 404 (except a signed proof for **read-only** `/sterling-build.json`) | Session verified, `Cache-Control: private, no-store` | `/login-qr.js` and `/favicon.svg` remain public login dependencies |
| `*.map`, `*.ts`, `*.tsx`, `*.jsx` | 404 | 404 | Prevent serving source/development artifacts |
| `/api/v1/auth/login`, `/api/v1/auth/telegram`, `/api/v1/auth/mfa/verify`, `/api/v1/auth/mfa/enroll/*`, `/api/v1/auth/refresh` | Available only for their intended methods | Backend validates credentials/challenges | The password step alone does not issue a navigation session |
| `/api/v1/auth/me`, `/api/v1/auth/logout`, private `/api/v1/*` | 401 without Bearer JWT | Backend JWT/MFA and role/feature checks | Cookie alone is insufficient |
| `/api/v1/media/{tv,radio}/document` | 401/403 without valid independent media document session | Validates revocable user/feature-scoped finite media cookie | Gateway allows only GET/HEAD to reach backend |
| `/tma`, `/api/v1/tma`, `/tma/operator` | Redirect to `/login?telegram=1...` | Gateway validates session before forwarding | Signed Telegram launch flow must be physically acceptance-tested |
| `/api/v1/stream/ws` | WebSocket 401 before upgrade | Backend revalidates token and subscription authorization | No tokens in WebSocket URLs |
| `/health`, `/__sterling_web_health` | Minimal liveness/readiness | A local same-process check or HMAC-scoped read-only proof can inspect SHA | No anonymous release identity over the public hostname |
| `/api/v1/kite/callback`, `/api/v1/kite/postback`, `/api/v1/deployment/webhook` | Auth protocol callbacks only | Existing signed state, checksum or HMAC validations | Validate real provider callback flows before production promotion |

## Static backend route analysis

`docs/security/2026-11-14-route-inventory.csv` contains **444 source-level endpoint/method declarations**. This includes **420 direct auth-dependency references**, **22 reviewed no-direct-dependency HTTP exceptions**, **one `HEAD` media-document variant**, and **one WebSocket handler**. The inventory generator fails on an anonymous candidate not represented by the existing `PUBLIC` allow-list in `backend/tests/unit/test_route_auth_coverage.py`.

**Not certification:** FastAPI may apply router-level dependencies or middleware not evident from the handler declaration; paths may include mount prefixes; generated OPTIONS/HEAD routes are not all explicit; dynamically registered routes outside the scanned module directory may exist. Run the actual backend route-coverage test and inspect registered OpenAPI paths and WebSocket routes on the exact deployed build.

## Verification completed in isolated tests

- Node gateway regression: anonymous app/deep links denied; anonymous private JS, build metadata and service worker denied; public login files load; non-bearer navigation cookie cannot invoke private APIs; MFA completion/refresh issues a navigation-only cookie; revocation fails closed; WebSocket upgrade denied without a valid session.
- Authenticated static requests are not accepted based solely on a fabricated `Authorization` header on the navigation request; they require a backend-verified navigation cookie.
- Frontend TypeScript typecheck and targeted login/recovery/sign-out tests.
- Production frontend build; public login document is independent of private SPA entrypoint; no generated frontend source maps.
- Real Chromium browser (isolated fake backend): anonymous `/administration` redirects to `/login` without fetching `/assets/*`; password-only login issues no navigation cookie; MFA completion issues an HttpOnly cookie; private pages subsequently load; backend session revocation redirects private navigations back to login; enrollment displays one-time recovery codes before opening the app.
- A second security release-identity integration test verifies anonymous SHA redaction, path-scoped HMAC authorization, expiration and denial of application JS and trading APIs.
- Backend test runner is available via `/workspace/sterling-qa/.venv`: 160 route/access/release tests + 109 production-auth/Telegram tests + 126 frontend-publisher/broker-token tests + 2 HMAC tests passed. Frontend selected 61 Vitest tests passed after fixing a startup cookie-clear race. Node gateway/browser suite: 11 tests passed. Frontend `tsc --noEmit` and `npm run build` passed.
- These are **selected** tests on a development checkout, not CI evidence or a full backend test run.

Tests use fake isolated backend responses; no live broker calls, no orders, no Kite credential consumption, no production database updates.

## Unknown/unverified items and release gate

1. **CURRENT PRODUCTION ANONYMOUS-ACCESS FAILURE:** The public hostname was intermittently unavailable with HTTP **530**, but while it was reachable on 14 November 2026, anonymous requests for `/`, `/login`, `/administration`, and `/assets/` all returned HTTP 200 with the private React app shell. Anonymous `/sterling-build.json` and `/__sterling_web_health` returned build metadata and SHA. Authenticated private API `/api/v1/auth/me` and `/api/v1/kite/accounts` returned 401. These observations are evidence the running public gateway is **not** the candidate login-only gateway. The public origin must not be claimed secured until exact-commit gateway/frontend rollout and repeated public negative probes succeed.
2. **CI and end-to-end coverage:** 397 selected Python tests and 11 Node/browser tests passed in the isolated clone, but the entire backend suite, real production authentication, cross-tenant fixtures, independent penetration test and exact deployed-SHA checks remain unverified. GitHub Actions checks for draft PR #671 did not start: GitHub reported failed recent account payments or spending-limit exhaustion. These are **billing/runner failures, not executed application-test failures**. Do not bypass them as passing checks.
3. **Role and tenant data separation:** No real standard-user-versus-admin or cross-tenant API fixture has been exercised here. Explicitly test BOLA/IDOR, feature-gate, administration, media and owner-scoped subscription boundaries.
4. **Authenticated users' own browser:** They can still see rendered data, client code, response bodies and locally stored bearer/refresh tokens using Developer Tools. To remove tokens from JavaScript, adopt an independently reviewed HttpOnly session/BFF redesign and migrate all REST/WebSocket/push clients together; this is not included in the present release change.
5. **Manager compatibility (candidate fix, not deployed):** The gateway creates a distinct 0600 local release-proof key at `.runtime/stack/release-probe.key` or `STERLING_RELEASE_PROBE_KEY`. A time-limited (30-second tolerance), method- and path-bound HMAC-SHA256 permits a read-only SHA from `/__sterling_web_health` or `/sterling-build.json` only. Corresponding Python/Node release clients now sign these probes, while the React update watcher reads `/sterling-build.json` using its verified navigation cookie. The proof never grants private JS/HTML, trading API or WebSocket access. Source compatibility and supervisor rollover must still be physically reviewed. The immutable published UI and the running Node gateway **must** advance together: publishing this frontend with the old gateway would not secure any route.
6. **Telegram/OAuth/mobile:** Test signed Telegram launch, MFA enrollment and recovery, authenticator handoff, Kite OAuth callback, iPhone Safari, TV/Radio iframe and WebPush on the candidate release.
7. **Other public origins:** Inspect and block direct exposure of any backend port, Vite development/preview server, standalone engine, Cloudflare bypass, extra tunnel or stale subdomain. Gateway access controls do not protect unexamined origins.
8. **Existing browser caches:** Previously cached JS cannot be retroactively made invisible. The candidate sets `private, no-store` and clears cache upon explicit sign-out where supported, but data already downloaded remains obtainable by its authorized recipient.

**Release decision: NOT CERTIFIED / DO NOT AUTO-PROMOTE.** The live public site currently exposes private UI bundles anonymously; correct that urgently through a coordinated authenticated gateway rollout when safe, or restrict the entire public hostname at the edge while preserving operator/local access. Keep current live-execution and safety controls unchanged. Obtain exact-commit backend test evidence, compatible build, public-origin HTTP/WS negative probes, functional MFA/Telegram acceptance, network exposure checks and independent approval before merge/deployment.
