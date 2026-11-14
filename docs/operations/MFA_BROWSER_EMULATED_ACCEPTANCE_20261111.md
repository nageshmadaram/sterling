# MFA Phase 3: desktop/Android/iPhone browser emulated acceptance

## Scope and boundaries

`frontend/playwright.mfa-acceptance.config.ts` runs a **synthetic** browser journey using the real React LoginGate and short-lived mocked login/challenge HTTP responses. It never uses a real user, TOTP seed, broker account or production endpoint. The test web server is a separate localhost Vite port (`127.0.0.1:5192`) and the Playwright matrix does **not** use the usual authenticated broker/Kite workspace fixture.

The matrix covers Desktop Chromium, Desktop WebKit, Android Chromium device emulation (Pixel 7 profile), and iPhone WebKit device emulation (iPhone 13 profile). Each profile exercises five contracts:

1. Six ASCII digits trigger one debounced attempt; five digits do nothing; rejected codes are not retried until the input changes.
2. A 24-character recovery code is only submitted after explicit verification.
3. `Start over` returns to password entry without submitting a pending authenticator code.
4. User-initiated clipboard button reads a **synthetic mocked** clipboard then triggers verification once; no OS permission claim.
5. On mobile, user-initiated authenticator-launch URI is platform-specific and does not contain existing TOTP secrets; desktop has no launch action.

## Execution evidence and limitations

- Initial full 3-case matrix: **12/12 PASS** after fixing the isolated Vite bind address and waiting for React event-handler initialization.
- Expanded 5-case matrix: 18/20 PASS on first run. The two failures happened **before page creation**, with `browserContext.newPage: Target page, context or browser has been closed` in Desktop WebKit; no application assertion executed.
- Desktop WebKit rerun with two permitted retries: **4 PASS, 1 FLAKY (passed on retry #1)**. `retries:2` is scoped to desktop WebKit to surface launch instability.
- Final complete 5-case × 4-project browser matrix: **20/20 PASS in one run (57.7 seconds, no retries taken)**. Prior WebKit process-launch failures remain documented instead of being erased from the audit.
- These are **desktop-engine/device-emulated** tests only. A Playwright iPhone profile is not physical iOS Safari; desktop WebKit is not a signed iOS build. Real authenticator app handoff, native clipboard permission, QR scanning, OS autofill, TMA initData, live service session/logout and recovery ceremony all remain separately unverified.

## Isolated invocation

```sh
cd frontend
npx --no-install playwright test -c playwright.mfa-acceptance.config.ts
```

Chromium and WebKit browser binaries must be installed locally. The test command never uses `e2e/auth.setup.ts` or its Kite fixture. No real credentials, server secrets, trading signals, broker orders or protected production state are involved.

**Do not mark Phase 3 complete until physical-device and Telegram Mini App acceptance evidence exists.**
