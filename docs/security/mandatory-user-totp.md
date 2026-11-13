# Sterling per-user mandatory TOTP MFA

## Scope

**Every new Sterling application sign-in** requires a personal time-based authenticator verification before any ordinary access or refresh token is minted. This includes administrator, web, native mobile, and Telegram Mini App identities. It does **not** substitute for the separate Zerodha Kite login/TOTP and does not authorize live broker execution.

### Login protocol

1. `POST /api/v1/auth/login` verifies username/password, and `POST /api/v1/auth/telegram` verifies signed Telegram launch data. Both return only `{challenge_token, requires_totp:true, setup_required}`; **neither issues an ordinary session**.
2. An unenrolled user calls `POST /api/v1/auth/mfa/enroll/start` with the challenge, scans the locally rendered QR / adds their personal setup secret to an RFC 6238 authenticator, and confirms using `POST /api/v1/auth/mfa/enroll/confirm`. The secret is shown only during enrollment; eight single-use recovery codes are shown once after verification.
3. An enrolled user calls `POST /api/v1/auth/mfa/verify` with the same short-lived challenge plus a time-based code, or a single unused recovery code. Successful verification issues MFA-marked access and refresh tokens.
4. Access, WebSocket, and refresh admission validate MFA state. A challenge token cannot be used as an ordinary token. Refresh preserves the original MFA `auth_time` and cannot extend the 24-hour absolute MFA session lifetime; ordinary access tokens have their normal short TTL.
5. Password updates, session revocation, authenticator resets, and user suspension invalidate the old session version. MFA enrollment and replay state are persisted in SQLite to coordinate concurrent workers.

### Administration

The existing **Administration > Login accounts** screen displays each user's MFA enrollment, last verification, and read-only recent security activity (20 redacted events) and supports *Reset authenticator*. The administrator must provide their **own unused current authenticator code**. Reset revokes the target's enrollment, recovery codes, pending challenges and all prior sessions, forcing fresh setup after the target's next correct password login. The administrator can create, edit, suspend and restore accounts through existing controls. **No administrator endpoint returns another user's enrolled TOTP seed**, and there is no MFA-off toggle. The Telegram **Users & access** form also authenticates the administrator with their own TOTP first; its short-lived access token is kept only in page memory.

### Cryptography and abuse controls

- Each TOTP seed is generated using 160 cryptographically random bits. Verification uses HMAC-SHA1, 6 digits, 30-second step, one-step clock tolerance and per-account replay prevention.
- Seeds are persisted encrypted with Fernet. Missing, default, equal, or short encryption/JWT signing keys fail closed for deployable MFA. Set independent, high-entropy environment-only `STERLING_SECRET_KEY` and `STERLING_JWT_SECRET` values (>=32 characters). Do **not** put them in source control or deployment logs. Preserve the encryption key in protected recovery storage; losing it prevents decrypting existing enrollments.
- Eight 96-bit one-use recovery codes per account are stored as hashes, not plaintext. Durable per-account MFA failure limits lock after five bad attempts for five minutes, plus independent per-IP MFA transport throttling. Password and refresh throttles remain in effect.
- Non-test runtimes require authentication even if `ENVIRONMENT=development` and a reverse proxy forwards `Host: localhost`. The `STERLING_UNDER_TEST` environment variable alone is insufficient to activate anonymous test identities; only an isolated pytest process with a disposable database is eligible for synthetic identity fixtures. The old remote anonymous development override no longer enables anonymous network admin access. Explicit simulated anonymous identity in existing hermetic tests is not an authorization model for public hosts.
- TOTP is not phishing-proof and does not protect stolen active session tokens, application XSS, injected JS, compromised hosts, vulnerable dependencies, or SQL injection. Longer-term hardening should consider WebAuthn/passkeys, HttpOnly cookie-backed rotating sessions, CSP, external rate limiting, and security monitoring.

## Coordinated rollout (not automatic)

1. **Confirm fail-closed broker safety and live-entry OFF.** Obtain a verified SQLite/database backup with a tested restore to an isolated destination. Back up encryption/signing keys securely. Check adequate free disk space.
2. Ensure the two independent strong keys exist in the intended production service environment and the database is writable. Ensure TLS for public Cloudflare/browser access. Do not publish enrollment secrets to logs, QR services or external hosts.
3. Validate backend + React frontend + native mobile + Telegram Mini App from the *same compatible release*. The new backend deliberately refuses the previous password-only client protocol. Do not promote the backend by itself to active clients.
4. On migration, **all pre-existing Sterling access/refresh tokens are invalidated** once. Log in as the administrator with password, enroll a personal authenticator, and securely save recovery codes. Then enroll or instruct each existing account to enroll. Test valid/invalid code, expired challenge, recovery, admin reset, revoked refresh, direct API access and protected WebSocket, including from a public tunnel.
5. Keep trading routing disabled until independent risk review. Validate all workspace roles and no unexpected broker connections/position operations. Confirm HTTPS/CORS and third-party launcher behavior.
6. If rollout fails, **disable public access and use maintenance mode**, not a rollback to password-only anonymous authentication. Preserve database and keys; repair or restore after verifying rollback safety. Monitor MFA failures, reset events and disk-health signals.

### Validation commands (disposable test database only)

```sh
PYTHONPATH=backend python -m pytest -q \
  backend/tests/unit/test_mandatory_totp.py \
  backend/tests/unit/test_auth_endpoint_hardening.py \
  backend/tests/unit/test_auth_environment_hardening.py \
  backend/tests/unit/test_route_auth_coverage.py \
  backend/tests/test_workspace_access.py \
  backend/tests/test_telegram_sign_in.py \
  backend/tests/test_tma.py
(cd frontend && npm ci && npm run build && npm run test -- --run)
(cd mobile && npm ci && npm run ts:check && npm test)
```

Production completion requires observing the *deployed* backend release SHA, live Cloudflare URL, successful end-to-end enrollment and challenge/refresh flows, and admin-managed re-enrollment. Passing synthetic tests alone does not constitute release authorization.

## Current draft-PR validation caveats

- At draft PR #606, a local full React suite run completed with **3269 passed / 1 failed**. The failing inherited SDL budget check reports `numericFontSize=2361` against the repository budget `2312`; direct comparison to the exact main checkout shows **the same 2361 count** and therefore **zero new design literals in this MFA change**. Do not raise the baseline merely to make the test green.
- GitHub Actions PR jobs have reported no runner and no executed steps. The Travis build has a failure status but detailed logs are unavailable to this cloud session. Local work-record validation and the secret scanner pass; those do not substitute for an executed CI run.
- Source readiness alone is insufficient to deploy authentication changes. A coordinated release, admin enrollment, device compatibility, key management, backup restoration, security review, and external public-host tests remain mandatory.
