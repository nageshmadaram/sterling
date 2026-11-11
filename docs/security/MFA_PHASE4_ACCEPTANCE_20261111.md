# Sterling MFA Phase 4: adversarial authentication and recovery acceptance

## Scoped evidence (isolated environment only)

The following probes run against disposable SQLite and synthetic auth fixtures. They do not inspect live credentials or enroll real accounts:

1. A correctly signed but database-expired MFA challenge cannot start enrollment or return its setup secret.
2. A valid TOTP step accepted for one challenge cannot be reused with a different unconsumed challenge.
3. A hexadecimal recovery code, including uppercase transcription, is single-use. Its stored record remains hashed and the five-failure lockout also blocks recovery codes.
4. Authenticated `/api/v1/auth/logout` revokes existing access/refresh tokens, and the stream identity checker rejects the revoked access token.
5. Administrator reset with the admin's own fresh code revokes the member's existing access/refresh tokens and removes enrollment.
6. Existing tests independently cover MFA challenge type, signed Telegram identity, rate limits, invalid code lockout, session expiry, user deactivation, route authentication and WebSocket admission.

The isolated run is source-level evidence, not a production security certificate. All tests use synthetic credentials, disposable SQLite and no broker connections.

## Production verification remaining

- Live HTTPS login, enrollment, one-time recovery display, logout, repeat sign-in and protected API/WebSocket smoke tests using **operator-owned** credentials; do not put any OTP, seed, recovery code or token into CI, screenshots or incident logs.
- Independently verified offline recovery copies of the **existing** `STERLING_SECRET_KEY` and `STERLING_JWT_SECRET`; do not rotate, display, hash into logs or replace these keys. Confirm permissions, controlled custody and ability to decrypt a disposable restored backup under the original encryption key.
- Review all populated secret storage surfaces, including system_config, Telegram target credentials, encrypted database columns and off-database protected stores. Earlier eight verified encrypted-column values do not prove every legacy store or recovery medium.
- Physical Android/iOS and Telegram Mini App signed-user acceptance, current infrastructure CI execution, and independent security/risk approval.

## Regression commands

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest -q \
  backend/tests/unit/test_mandatory_totp.py \
  backend/tests/unit/test_auth_endpoint_hardening.py \
  backend/tests/unit/test_auth_environment_hardening.py \
  backend/tests/unit/test_route_auth_coverage.py \
  backend/tests/test_workspace_access.py \
  backend/tests/test_telegram_sign_in.py \
  backend/tests/test_tma.py \
  backend/tests/test_release_control.py \
  backend/tests/test_release_control_manager_identity.py
```

## Release conditions

The backend recovery-code normalization is a backend source delta. It must **not** be published as frontend-only. Preserve running broker backend, immutable rollback backup/restore proof, SAFE_MODE and global HALT, and require the documented coordinated maintenance and MFA-client release. Source merge alone cannot certify installed production recovery.
