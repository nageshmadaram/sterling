# Sterling sign-in and MFA — compact mobile flow

Date: 17 November 2026  
Scope: presentation and user interaction hierarchy only; protected auth endpoints and business logic untouched.  
Delivery: source in PR #691; **not approved, merged, deployed or real-device verified** at this review.

## Information architecture

```text
Password screen
  Sterling identity
  Sign in
  Username
  Password [Show/Hide]
  Remember this device (existing session preference)
  [ Continue ]                         ← only primary action

    server-validated challenge; no tokens issued yet
                       |
                       v
Verification screen
  Step 2 of 2
  Enter your code
  [ 6-digit authenticator code ] [Paste]
  Auto-verify after six digits (unchanged)
  [ Verify and sign in ]               ← explicit retry/fallback
  Open authenticator app              ← quiet link, mobile only
  Recovery code                       ← one alternate method
  Need help signing in?               ← collapsed disclosure
  Change account                      ← unobtrusive back action

  Recovery switch:
    [ 24-character recovery code ] [Paste]
    [ Verify and sign in ]
    Authenticator code                 ← switch back
    No automatic recovery submission

New enrollment:
  Scan QR or copy key / open app
  [ 6-digit authenticator code ]
  [ Activate authenticator ]
  Store eight one-time recovery codes
  [ Continue ] only after saving
```

## Visual contract

| Property | Light | Dark |
| --- | --- | --- |
| Primary warm background | `#FFF5F0` | `#241A14` |
| Primary text | `#B94714` | `#FFB399` |
| Brand border/focus | `#FF5722` | `#FF5722` |
| Primary hover | `#FFF0E8` | `#33221A` |
| Primary pressed | `#FFECE6` | `#3A241A` |
| Content column | Up to 420px | Up to 420px |
| Touch targets | At least 40–49px; main actions >=48px | Same |
| Typography | Compact with native 16px inputs to prevent phone zoom | Same |

Main form appears near the top of mobile screens, without a vertically centered block or oversized shadows. Sign-in body uses responsive safe areas. Main actions retain Home orange identity. The custom-accent appearance override remains opt-in and contrast-checked. Dark appearance retains its independent palette.

## Behavior and security invariants

1. User identity is established by the existing password endpoint and then by a personal TOTP/recovery challenge; no authenticated workspace or broker data is exposed before verification.
2. Existing URL/route restrictions, login-only public page, logout cookie cleanup, and redirect allowlist remain unchanged.
3. Debounced six-digit OTP auto-verification continues, including stale-attempt cancellation. Recovery must still be explicitly submitted.
4. Clipboard read only happens after a paste button tap; QR/setup key handling and one-time recovery codes remain unchanged.
5. Verification app shortcut cannot access codes or secrets; it only opens the installed app if supported.
6. Session persistence, Remember this device state, Telegram authentication and existing broker/authentication APIs are untouched.
7. SHADOW, SAFE_MODE, HALT, live broker routing, risk controls, and trading state remain unchanged.

## Acceptance matrix

| Journey | Expected |
| --- | --- |
| New password sign-in | One dominant Continue action, concise helper copy, correct validation errors |
| Standard verification | Code field and auto-verification; one visible primary button |
| Switch to recovery | 24-character field, no OTP auto-submit, single primary submit |
| Switch back | Reset to 6-digit input with original autofill attributes |
| Open authenticator | Simple link; never a second full-width orange CTA |
| Lost authenticator | Collapsed help expands on demand; admin reset guidance available |
| Start over | Revoke/discard pending challenge, clear secrets, return to username/password |
| First-time enrollment | QR, manual key, app link and recovery-code handoff still reachable |
| Phone and webview | 320, 360, 390, 412, 430px; portrait, small landscape, no clipping |
| Accessibility | Keyboard focus, field labels, disabled state, readable tokens, reduced motion |
| Theme variants | Light/dark, Sterling Control, Stellar, Magic, Meridian, Europe, custom accents |
| Production | Reviewed merged SHA equals local frontend and public HTTPS release identity |

## Evidence and unresolved gates

Source-level checks confirmed expected IDs/endpoints and computed token contrast minima: light 4.628:1; dark 8.403:1 across resting, hover and pressed states. Synthetic unit and browser regression **source** has been authored, not executed in a trusted runner. GitHub Actions failed without usable job-step results; Travis and independent review are not confirmed complete. Connected Box host cannot start due to empty wallet.

**Stop condition:** Do not merge or publish on source inspection alone. Run the targeted Node/Vitest/TypeScript/Playwright suites and production frontend build; obtain required approvals and passing CI; publish through existing reviewed frontend-only procedure; verify exact deployed SHA plus real Android/Telegram webview screenshots. No backend restart for this UI change.
