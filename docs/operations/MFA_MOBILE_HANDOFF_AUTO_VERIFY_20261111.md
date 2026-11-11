# Mobile authenticator handoff, paste and automatic verification

## Scope

This frontend-only feature builds on PR #616 and does not change the backend, user authentication policy, broker execution or recovery-secret storage.

- For new MFA enrollment, **Open authenticator app** retains the authenticated account-specific `otpauth://totp/...` setup URI. Mobile OS/app support is device-specific. QR and manual setup-key copy remain available.
- During verification of an **already enrolled** account, an iPhone/iPad receives a best-effort `otpauth://` launch shortcut; Android Chrome receives a user-initiated intent to the Google Authenticator package. This is an *app launch* aid, not an enrollment URI and not a universal link supported by every authenticator. Never reconstruct or reveal the existing TOTP secret to open the app. An uninstalled/incompatible app may not open. iPhone Safari native OTP autofill and manual paste are fallbacks.
- The user must return to Sterling and paste/type/autofill the code. A website cannot extract or copy the six-digit code out of another installed authenticator. The paste button reads the clipboard **only upon a user's tap** and never logs clipboard contents.
- Exactly six ASCII digits in the authenticator field, whether typed, autofilled or pasted, trigger a single verification attempt after a 280ms debounce. A synchronous ref prevents duplicate submits. Invalid/failing codes do not create retry loops. The manual Verify button remains available.
- A recovery code consists of 24 hexadecimal characters and **never** auto-submits; the user explicitly confirms it. Server-side verification, nonce consumption, MFA enrollment and fail-closed rules remain unchanged.
- Start over cancels an in-flight authentication request and prevents a late response from installing tokens or reopening MFA. Successful first enrollment still requires the recovery-code save step.

## Validation and acceptance

```bash
cd frontend
npx --no-install vitest run src/components/auth/__tests__
npx --no-install tsc --noEmit
npm run build
```

Targeted tests cover six-digit auto verification, no duplicate taps, rejected-code no-loop behavior, recovery-code manual submission, paste-triggered verification, enrollment recovery-code checkpoint, and canceled verification. The mobile shortcut markup is tested for synthetic iOS and Android user agents. No real credential or broker session is used.

**Not verified by automated browser simulation:** An actual iPhone Safari installed authenticator handoff, Android Chrome app handoff, native OS autofill after switching back, or production remote-host login. Complete these acceptance tests on real devices before marking end-to-end UX verified. In particular, the bare `otpauth://` verification shortcut may not be handled by some apps; never claim universal app support. Do not add master codes, generate another user's live TOTP or bypass backend MFA for convenience.

## Publishing

Merge to `main` only after exact frontend typecheck, unit tests, build and review. The production host must run the canonical immutable UI publisher and report the **new** `__sterling_web_health.release_commit`. The release publisher checks unchanged Python backend and critical API contracts and specifically verifies the previously reviewed MFA Node gateway behavior. The broker-owning backend must not restart. Preserve HALTED and SAFE_MODE. A GitHub merge by itself is not a production deployment.
