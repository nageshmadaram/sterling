# SterlingHQ — backend-compatible web presentation

This release is based on the existing published, backend-compatible UI commit `3778f3e991d142a2a2fd47853c60fca9c35707d3`, not the divergent `main` history.

## Scope

Only `frontend/` (public HTML/PWA title, React labels and accessibility text, workspace/header/footer, account and Kite presentation, media labels, unit/E2E expectations) plus this offline runbook. No backend application code, auth wire keys, broker-provider implementations, mobile package IDs, release manager source, gateway, order/position state or service configuration is changed.

The full product rebrand remains merged on `main` as PR #745; do not try to frontend-only publish `b3f7b87995d19f85e7feec799a4850c35632e0f3` against running backend `da35478086d324173b2033c01e79681c234f8845` because its backend source changed. This branch is presentation-only; Telegram backend-generated text and native app display name require separate controlled updates.

## Evidence required before publication

1. Compare the candidate against the running backend SHA: backend tree and protected client transport/build contracts must be identical; all changed paths must be frontend or docs only.
2. Run `cd frontend && node --test scripts/tests/sterlinghq-presentation.node-test.mjs scripts/tests/login-presentation.node-test.mjs && npm run build` on an isolated checkout.
3. Run targeted sign-in/MFA, Stellar/LightV2 navigation, footer, radio/TV, PWA and accessibility checks. Record failures; do not misstate an unexecuted test as green.
4. Confirm at least 2 GiB spare, valid immutable build metadata and unchanged protected broker PID. Keep SAFE_MODE and live execution policy unchanged.
5. On the existing pinned presentation manager, fetch the compatible release ref only and observe an immutable build. Confirm local, dev alias, Cloudflare served SHA and rollback candidate before recording production delivery.

The production pinned release branch must not be forced or replaced by divergent main. Independent review was waived by the owner for the SterlingHQ upgrade; this waiver is not permission to bypass executable compatibility checks.
