# KITE access-token reveal: release acceptance (NO-GO until verified)

> **SUPERSEDED — 5 November 2026.** The access-token disclosure UI has been removed from the Kite session overlay in PR #521. The acceptance plan below is retained only as historical context and MUST NOT be used to claim that a Reveal/Copy UI is available or should be deployed. The underlying backend token-disclosure endpoints remain, unchanged, and require a separate review if retirement is desired. See [`KITE_ACCESS_TOKEN_UI_REMOVAL_TODO.md`](KITE_ACCESS_TOKEN_UI_REMOVAL_TODO.md) for the current release task.

**Feature:** Masked, explicit Reveal / Show / Copy of the *current* Zerodha Kite access token in the `Zerodha Kite Active` overlay. This is not the single-use request token or the API secret.

**Scope:** `nageshmadaram/sterling`; currently tracked in draft PR #444. Broker execution authorization is **never** inferred from this feature, successful MFA, green HTTP health, or a matching frontend SHA.

## 1. Source and security verification (required before merge)

- Resolve the **current PR head SHA** and freeze it for an acceptance run. Re-check if any commits change.
- `scripts/verify_kite_token_feature.sh <exact-40-character-PR-head-SHA>` from that clean checkout. It runs focused Python tests, React tests, a TypeScript + Vite build, checks disk headroom, and **does not** log in to or modify a real broker.
- Required negative cases: user/simulation/delegated owner/paper account rejection; wrong account and token-version rejection; TOTP enrollment expiry, replay, 5-strike lockout, cross-account challenge, and no retries bypassing 429. Never return secrets in ordinary GET status/account endpoints.
- A token reveal must **never** invoke the auto-renewing `ensure_session`, `renew`, `clear_session`, broker orders, or `set_identity`. The sole broker operation during reveal is a read-only `get_profile`, and its returned Kite `user_id` must equal the bound owner account's stored Kite `kite_user_id`.
- Verify no credentials enter server logs, browser storage, captured screenshots, analytics, source maps, URL params, or exception messages. Challenge and token response headers must include `Cache-Control: no-store`.
- Verify frontend: masked initially, explicit TOTP challenge, copy only after proof, Show/Hide, 20-second hide, blur/close/account-switch cleanup, and **in-flight response suppression** after the browser loses focus.
- CI **must show actual executed test steps**, not merely workflow conclusion `success` or `failure`. If GitHub Actions cannot allocate runners or has billing issues, the clean host test output must be captured against the exact SHA, with the limitations recorded. Never claim tests passed when jobs have zero steps.

## 2. Source merge gate

- Review the diff and any reviewer security findings; no unreviewed source changes or surprise dependency updates.
- Merge **only when** step 1 has executed green and the release is approved for a code merge; merging source **is not** a live broker deployment.
- Record PR head, merge SHA and test transcript hashes. Keep live entry and kill-switch behavior unchanged.

## 3. Backend deployment gate (no automation from this checklist)

- First confirm through Kite broker-side records: *all active and pending positions/orders for the relevant account* and protective responsibility. Historical two externally managed positions mean **broker flatness is unknown** until independently checked.
- Confirm operator-authorized maintenance/restart, backup/restore readiness, secret encryption key, DB capacity, kill switch, callback, static egress requirements, and current running SHA. Do not restart while unprotected exposure could be affected.
- Back up and verify persistent databases before a controlled backend upgrade. **Never change or rotate** `STERLING_SECRET_KEY` as part of the upgrade.
- Deploy the exact reviewed merge SHA under the existing supervisor only after the broker-exposure condition and operator go/no-go have been recorded. Validate the backend's actual loaded SHA and OpenAPI route registration; no live order routing or automatic trading permission is enabled.

## 4. Frontend / Cloudflare publication

- Publish the frontend from **the same backend-compatible reviewed release** using Sterling's committed-release publisher; do not bypass runtime compatibility because a new backend endpoint is required.
- Verify `/__sterling_web_health`, `/sterling-build.json` and `/sterling-changelog.json` **at localhost and the current Cloudflare hostname**. All must report the exact reviewed frontend SHA. A git merge alone does not publish.
- Verify on fresh desktop and mobile sessions without deleting browser data / queued UI preferences.

The read-only release receipt is run from the exact deployed checkout, after the broker-safe deployment has already been authorized and completed:

```bash
python3 scripts/verify_kite_token_runtime.py \\
  --backend-sha <exact-running-backend-SHA> \\
  --frontend-sha <exact-published-frontend-SHA>
```

It checks the local backend identity, protected route definitions in OpenAPI, and localhost/Cloudflare build identities. It never requests a broker token, MFA challenge, or order. A successful receipt still **does not** certify end-user token reveal, flat broker positions, or live trading authorization.

## 5. End-to-end acceptance (real account, no orders)

- On a verified owned, active, **live** Kite account, open the `Zerodha Kite Active` overlay. The Access Token section must be visible and masked; it must not request/disclose the token on passive card render.
- Enroll authenticator with current Sterling password and a new TOTP. Confirm once. Verify wrong/expired/replayed codes fail, challenges expire, and cross-account attempts fail.
- Use a fresh TOTP to explicitly Reveal; validate the **existing** token against Kite's read-only profile; show hidden field, then Show and Copy only on operator action. Do **not** print, capture, paste or log a real token in test artifacts.
- Verify 20-second timeout, loss-of-focus cleanup, overlay close, and a slow response that arrives after blur. Confirm broker token/expiry/session ID and account identity are unchanged across reveal.
- **Do not declare complete** until the actual mobile and desktop UI, backend runtime SHA, Cloudflare release SHA, and broker-side read-only evidence are all recorded.

## Current state

PR #444 is source work under review, not a deployed feature. The prior Cloudflare frontend-only hotfix `c9bb63efe582db9beb0639506573f6032bc933d9` contains no token-reveal backend route. Historical backend SHA `3a3a5d9837e4093d551d8467bfab13e9d6e5b998` cannot serve this feature. GitHub Actions failed to provide executed steps on recent PR checks; that is unresolved infrastructure, **not a code test result**.
