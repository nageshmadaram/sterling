# Native mobile MFA acceptance (React Native / Expo SDK 58)

## Scope

The native `mobile/src/components/LoginGate.tsx` now follows the six-digit automatic verification protocol, with an explicit clipboard tap and a separate, manual-only 24-character recovery-code mode. After a 280-ms idle window, six ASCII digits start at most one challenge attempt until the user edits the code or explicitly retries. Start-over aborts the request and prevents its late result from installing a session. Enrollment never enters the app until eight recovery codes are displayed and explicitly acknowledged. Native preference retry work cannot start after the session was cleared.

A user-initiated `otpauth://` deep link is offered for new enrollment (account-specific) or a best-effort verification app handoff (generic scheme). The latter does **not** reveal or reconstruct enrolled TOTP seeds. Installed-app handling is OS-specific: unsupported links show a manual-switch fallback. The iOS `LSApplicationQueriesSchemes` allowance is added for `otpauth`; this does not install, select, or guarantee any authenticator. Expo Clipboard is accessed **only after tapping** Paste. Codes are never sent to logs, telemetry or an unrelated service.

The native Settings sign-out sends one authenticated request to Sterling's existing `/api/v1/auth/logout` (server-wide token revocation), then clears local access/refresh tokens and stops background retry. A network failure still signs out locally but displays an explicit warning that server-wide revocation was not confirmed; a late old logout must never clear a newly authenticated session.

Keyboard avoidance and scrolling support small native viewports. Browser/Safari/Telegram web flows are maintained independently by the merged PR #620; this native patch does not modify frontend, Python, broker, databases, or release publisher.

## Executed isolated verification

```sh
cd mobile
npm ci --no-audit --no-fund
npm run ts:check
npm test
```

Mobile: 49 tests passed (including three input-policy and three logout-race/revocation transport tests); TypeScript: passed. The web PR #620's separate 43 targeted React authentication tests were independently rerun with 43 passes before merge.

## Physical-device acceptance that remains open

- iPhone Safari web flow: OTP autofill, installed authenticator handoff, paste, focus/keyboard and recovery checkpoint
- Android Chrome web flow: Google Authenticator launch or clear fallback, paste and six-digit automatic verification
- iOS and Android **native app**: installation/configuration of `otpauth` handler, clipboard permission, keyboard scrolling, loss of focus, restart while request pending, device clock skew
- Telegram Mini App: signed initData challenge, TOTP enrollment/verification, session refresh, logout and reauthentication; never treat the Telegram login as a substitute for Sterling TOTP
- Verify the native sign-out request reaches the actual backend, and that server-side revocation denies protected HTTP/WebSocket calls; the isolated backend regression suite covers token revocation

A simulated UI test does not establish physical-device support. No production secrets, real OTP values, live broker orders, service restarts, releases, or public app publications were used here.

## Release boundary

This is a native-only source change. A Git merge does not update installed iOS/Android clients. Any native build/distribution requires platform signing, review, on-device testing and confirmation of backend-compatible API contracts. SAFE_MODE, durable HALT and unauthorized live broker routing remain unchanged.
