# Mandatory MFA public gateway repair (11 November 2026)

## Incident

The November 11 coordinated rollout deployed React and FastAPI at `258dbe8b3a9eadfb6d52dfb5791bfd547d157e8a` and verified the backend health SHA. Nevertheless, users who passed Sterling password or signed Telegram identity verification could not start TOTP enrollment. The UI showed "Preparing your authenticator setup" while the public gateway returned `401 {"detail":"Sign in to Sterling or open the desk from Telegram."}`.

## Root cause and repair

`scripts/serve_frontend.mjs` permits anonymous `/api/v1/auth/login`, `/refresh`, and `/telegram`, but did not forward challenge-only MFA requests. Those requests cannot include an ordinary bearer token because FastAPI intentionally issues access/refresh credentials only **after** successful TOTP enrollment or verification. Node incorrectly rejected the three MFA operations before FastAPI could validate the short-lived signed challenge.

Allow **only POST and CORS preflight OPTIONS** for the exact paths:

- `/api/v1/auth/mfa/enroll/start`
- `/api/v1/auth/mfa/enroll/confirm`
- `/api/v1/auth/mfa/verify`

Do not allow general `/api/v1/auth/mfa/*`, GET/PUT/DELETE, protected accounts, management, broker routes or arbitrary bearer bypass. Upstream FastAPI continues enforcing short-lived signed challenge, durable nonce and replay checks, rate limiting, per-user enrollment, OTP/recovery verification, and session issuance exclusively on success. A challenge is not a normal bearer token.

## Isolated verification

```bash
node --test scripts/tests/mfa_gateway.test.mjs scripts/tests/tv_gateway.test.mjs scripts/tests/public_static_asset.test.mjs
PYTHONPATH=backend backend/.venv/bin/python -m pytest -q backend/tests/unit/test_mandatory_totp.py backend/tests/unit/test_auth_endpoint_hardening.py backend/tests/unit/test_auth_environment_hardening.py backend/tests/test_telegram_sign_in.py
```

## Operator-only gateway rollout

This patch **does not change FastAPI authentication code, data stores or the published React assets**. After reviewing and fetching the merged SHA on the Ubuntu host, use a clean fast-forward checkout and restart only the existing `sterling-web.service`. The systemd-owned presentation manager restarts Node from `scripts/serve_frontend.mjs`; do not run an additional `./sterling.sh up`. **Do not restart the broker backend** or bypass publisher source-skew checks; the currently published React SHA can legitimately remain the prior release.

Use an intentionally invalid challenge (never a real token) to verify that the public gateway forwarded the request: a `401` with `Invalid or expired authentication challenge` comes from the FastAPI challenge validator; the old `Sign in to Sterling or open the desk from Telegram.` is a gateway rejection. Check both local port 5180 and public HTTPS before asking users to retry. In the actual browser, start a **fresh** password/Telegram sign-in to obtain a new challenge; older ten-minute challenges expire. Verify QR/setup secret appears, real authenticator TOTP confirms, recovery codes display exactly once, `/api/v1/auth/me` succeeds, and ordinary protected routes remain unauthorized without a full MFA session. Never send login passwords, tokens, QR codes or recovery keys to incident logs.

If the gateway restart fails, retain the last healthy trading backend, inspect `systemctl --user status sterling-web.service` and `.runtime/stack/web.log` and preserve the last published assets. Public-site sign-in remains **not accepted** until a full enrollment/verify/recovery smoke check succeeds; no broker execution authority is implied.
