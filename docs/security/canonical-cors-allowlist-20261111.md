# Canonical Sterling API — explicit browser Origin allowlist

**State: DRAFT / NO-GO for deployment.** This change is separate from mandatory per-user MFA PR #606 and legacy standalone-engine hardening PR #607.

## Finding

`backend/main.py` configured `CORSMiddleware` with `allow_credentials=True` and a permissive `allow_origin_regex` accepting arbitrary `*.trycloudflare.com`, loopback and RFC1918 LAN hosts over HTTP or HTTPS.

This is an unnecessarily broad cross-origin browser trust boundary. The actual risk depends on cookie/session transport, browser Origin semantics and login state; **CORS is not an authentication or authorization mechanism**.

## Implementation

- Remove the implicit origin regex. Only explicit `settings.cors_origins` values may receive cross-origin browser read permission.
- Keep existing request methods, headers, authentication, broker safety gates, TMA routing, deployment and Cloudflare tunnel unmodified.
- Add focused isolated CORS behavior/contract tests at `backend/tests/unit/test_canonical_cors_allowlist.py`.

## Rollout prerequisites — do NOT merge or promote until verified

1. Record the effective `CORS_ORIGINS` value **without exposing secrets**. Configure each required trusted browser Origin explicitly, as an exact scheme + host + port. Avoid wildcards and `null`. The named primary public origin is `https://www.sterlinghq.me`. If `https://sterlinghq.me` serves cross-origin pages, explicitly include it too.
2. Verify normal same-origin public web login, auth refresh, password and TOTP completion in PR #606, administration, Kite OAuth redirects, streaming, WebSockets, mobile, Telegram Mini App and embedded media. CORS is browser-only; native clients still require backend authorization.
3. Test a deliberately disallowed `https://attacker.trycloudflare.com` Origin and untrusted LAN origin: no `Access-Control-Allow-Origin` response, including preflight. Confirm intended official Origins still receive allowed responses.
4. Check that removing the regex does **not** break authorized temporary tunnel/mobile development paths; configure exact origins only where needed and remove them when unused.
5. Run focused CORS tests, full backend regression, frontend E2E, independent security review, and CI with real executed runner steps. Current repo Actions have previously failed before job steps; a red job with 0 steps is not a code-test failure.
6. Preserve `STERLING_LIVE_EXECUTION=false` and engaged `SAFE_MODE`. No merge, service restart, production deploy, credentials rotation or broker order is performed by this PR.

## Test command

```bash
cd backend
python3 -m pytest tests/unit/test_canonical_cors_allowlist.py -q
```

**Important:** A successful CORS test is not tenant isolation, CSRF, SSRF, MFA or authorization certification. Other security tasks remain open in issue #468.
