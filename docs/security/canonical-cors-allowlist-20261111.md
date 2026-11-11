# Canonical Sterling API — explicit browser Origin allowlist

**State: DRAFT / NO-GO for deployment.** This change is separate from mandatory per-user MFA PR #606 and legacy standalone-engine hardening PR #607.

## Finding

`backend/main.py` configured `CORSMiddleware` with `allow_credentials=True` and a permissive `allow_origin_regex` accepting arbitrary `*.trycloudflare.com`, loopback and RFC1918 LAN hosts over HTTP or HTTPS.

This is an unnecessarily broad cross-origin browser trust boundary. The actual risk depends on cookie/session transport, browser Origin semantics and login state; **CORS is not an authentication or authorization mechanism**.

## Implementation

- Remove the implicit origin regex. Only explicit `settings.cors_origins` values may receive cross-origin browser read permission.
- Validate every configured origin before serving: reject wildcard, null, malformed/credential-bearing URLs and remote HTTP. Loopback HTTP remains supported for local development.
- Provide a credential-redacted, read-only host network/tunnel preflight at `scripts/security_network_preflight.py`. Its results must be collected on the **actual Ubuntu production host**, not inferred from Box/cloud QA.
- Keep existing request methods, headers, authentication, broker safety gates, TMA routing, deployment and Cloudflare tunnel unmodified.
- Add focused isolated CORS behavior/contract tests at `backend/tests/unit/test_canonical_cors_allowlist.py`.

## Rollout prerequisites — do NOT merge or promote until verified

1. Record the effective `CORS_ORIGINS` value **without exposing secrets**. Configure each required trusted browser Origin explicitly, as an exact scheme + host + port. Avoid wildcards and `null`. The named primary public origin is `https://www.sterlinghq.me`. If `https://sterlinghq.me` serves cross-origin pages, explicitly include it too.
2. Verify normal same-origin public web login, auth refresh, password and TOTP completion in PR #606, administration, Kite OAuth redirects, streaming, WebSockets, mobile, Telegram Mini App and embedded media. CORS is browser-only; native clients still require backend authorization.
3. Test a deliberately disallowed `https://attacker.trycloudflare.com` Origin and untrusted LAN origin: no `Access-Control-Allow-Origin` response, including preflight. Confirm intended official Origins still receive allowed responses.
4. Check that removing the regex does **not** break authorized temporary tunnel/mobile development paths; configure exact origins only where needed and remove them when unused.
5. Run focused CORS tests, full backend regression, frontend E2E, independent security review, and CI with real executed runner steps. Current repo Actions have previously failed before job steps; a red job with 0 steps is not a code-test failure.
6. Preserve `STERLING_LIVE_EXECUTION=false` and engaged `SAFE_MODE`. No merge, service restart, production deploy, credentials rotation or broker order is performed by this PR.

## Public gateway browser-response protections

A read-only public-site audit before this draft was deployed showed:
- `/`: no HSTS, the existing script-nonce CSP present (the observed `unsafe-inline` was within the **style policy**, not proof that arbitrary scripts were allowed), nosniff and no-referrer present, framing controlled by CSP for Telegram.
- `/__sterling_web_health`: no HSTS, no CSP, no nosniff or referrer policy.

This draft adds `Strict-Transport-Security: max-age=31536000` to Node gateway responses, including proxied API responses, redirects and health. Browser HSTS is enforced when the public Cloudflare HTTPS connection carries the header; local `http://127.0.0.1` developers do not gain HSTS enforcement. It deliberately excludes `includeSubDomains` and `preload` until every Sterling subdomain and recovery access path has been verified.

The public release-health JSON gains `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; base-uri 'none'`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`. Static responses gain a restrictive feature `Permissions-Policy` disallowing camera, microphone, geolocation, payment and USB. Existing SPA nonce-based script CSP and backend TV/radio media document policies remain unchanged. Do **not** send `X-Frame-Options: DENY` globally: authenticated Telegram embedding uses a deliberate CSP frame-ancestors allowlist.

The isolated `node --test scripts/tests/tv_gateway.test.mjs` passed at candidate `365ecbf3d259893674a0470c59263346c16236e7`, including the health, trade-shell security headers and preserved Telegram embedding behavior. `backend/tests/unit/test_canonical_cors_allowlist.py` passed 18/18. This does not prove production headers until release publication and a live response-header recheck.

## Actual-host network exposure acceptance

Running this script on the user's Ubuntu host is required to verify host-local ports; running it in a cloud test container provides evidence **only for that container**.

```bash
cd "$HOME/Sterling"
python3 scripts/security_network_preflight.py
# If cloudflared uses a readable local YAML config, also supply its path:
# python3 scripts/security_network_preflight.py --tunnel-config /path/to/cloudflared/config.yml
```

The command inspects `ss -H -ltn` without reading process command lines or secrets. It flags the canonical backend (8000), frontend/gateway (5180), or legacy engine (9000) listening on non-loopback addresses. A missing required port is UNKNOWN, not a silent PASS. When a local named-tunnel YAML config is given, ingress may target only `http://127.0.0.1:5180` (or equivalent HTTPS/loopback). Authenticated dashboard-managed Cloudflare routes, firewall rules and externally reachable ports remain **UNKNOWN** without independent verification.

Exit codes: 0 = locally checked surfaces pass, 1 = unapproved listener/ingress detected, 2 = evidence incomplete. A PASS does not certify Cloudflare dashboard routes, login MFA, firewall, remote reachability or risk gates.

Isolated tests (Box-compatible, not host proof):

```bash
python3 -m unittest scripts/tests/test_security_network_preflight.py -q
node --test scripts/tests/tv_gateway.test.mjs
```

## Test command

```bash
cd backend
python3 -m pytest tests/unit/test_canonical_cors_allowlist.py -q
```

**Important:** A successful CORS test is not tenant isolation, CSRF, SSRF, MFA or authorization certification. Other security tasks remain open in issue #468.
