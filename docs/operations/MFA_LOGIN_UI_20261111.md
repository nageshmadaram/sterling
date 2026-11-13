# Sterling MFA sign-in redesign — 11 November 2026

## Scope and safety

Responsive frontend-only redesign of sign-in, authenticator enrollment, verification and recovery-code input. No broker paths, backend authentication APIs, MFA secrets, user account policies, order-routing logic or databases change.

- Use a single centered authentication card at desktop/tablet/phone widths. Preserve safe-area space, vertical scrolling, responsive padding and minimum 44 px touch controls.
- Eliminate competing layout overrides by applying scoped `.sterling-signin` rules **after** the existing product styles. Preserve themes using existing brand/border/background tokens.
- Private QR is centered within an explicit bordered panel; setup key is selectable with a safe Copy button and an app opener presented as a large button. `otpauth:` deep linking depends on installed OS/app support; QR and manual key are the fallbacks.
- Verification provides explicit authenticator versus recovery-code tabs; validates six digits versus 24 hexadecimal characters; clipboard reads only after user taps Paste, never logs or auto-submits clipboard data.
- Start over clears username/password/challenge/secret/recovery state; forces explicit password-entry mode; suppresses late session or Telegram auto-sign-in effects; increments challenge generation and aborts pending code-verification requests before token installation. The query parameter `sterling_login=1` persists until a successful explicit sign-in.
- Existing server-side mandatory MFA remains enforced. This frontend cannot skip enrollment or approve logins.

## Reproducible verification

Run on the reviewed SHA:

```bash
cd frontend
npx --no-install tsc --noEmit
npx --no-install vitest run src/components/auth/__tests__
npm run build
```

Isolated browser acceptance completed with mocked password and enrollment HTTP endpoints, synthetic QR/setup secret and local Vite preview on 127.0.0.1:5199. Check viewport widths and orientation `320x568`, `375x812`, `390x844`, `768x1024`, `1440x900`, `667x375`. For all these viewports verify no horizontal overflow, card and controls remain within viewport, app opener is at least 44px tall, and Start over returns to the password form without an additional login request. This Chromium mock-based check is not an iOS Safari acceptance claim; verify Safari on a real device before claiming Safari parity.

The development screenshots are synthetic and contain no authentic Sterling QR/key. Public UI security acceptance must avoid logging a real TOTP secret, QR or backup codes; any publicly shared real private setup secret should be considered compromised and re-enrolled.

## Publication

Use the immutable frontend-only publisher from the reviewed commit, `scripts/promote_prebuilt_ui.sh`, after confirming that GitHub main has not advanced unexpectedly and the host backend runtime source has not changed from its reviewed revision. This command checks disk safety and backend compatibility and leaves the trading backend and Cloudflare tunnel untouched. A successful GitHub merge is **not** evidence of live frontend publication. Verify public `__sterling_web_health.release_commit` matches the intended UI SHA and repeat desktop/mobile login acceptance. Do not restart the broker-owning Python backend for this UI change, and retain existing SAFE_MODE/HALTED configuration.
