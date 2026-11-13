# Narrow MFA gateway release-compatibility exception — 11 November 2026

## Problem

The frontend UI commits are compatible with the running broker Python backend at `258dbe8b3a9eadfb6d52dfb5791bfd547d157e8a`: the full backend Git tree and critical frontend API transport contract files are unchanged. However, source history also includes PR #615's previously deployed Node gateway fix. The immutable frontend-only publisher refuses `scripts/serve_frontend.mjs` by default as an executable source path, returning `UNAPPROVED_SOURCE_PATH_scripts/serve_frontend.mjs`, and keeps the old published UI.

## Exception limited to one already-reviewed patch

This release-manager patch does **not** exempt Node gateway changes in general, backend changes, broker changes, dependency changes or unknown scripts. It admits only the exact reviewed Git blob transition:

- Original `scripts/serve_frontend.mjs` Git blob: `77ba39803a20cbb6843adda7b135cbf283e3e443`
- Fixed PR #615 Git blob: `ab7fe5143b30c89ecfc7dc6886c0d7c7227dd63e`

Both must be present at the old running backend commit and proposed UI commit respectively. The sole PR #615 isolated test `scripts/tests/mfa_gateway.test.mjs` is admitted as an exact nonruntime test file, not an executable service path. Then the **already running** local Node gateway must reject an intentionally invalid, bearer-free `POST /api/v1/auth/mfa/enroll/start` with FastAPI's exact `401` and `Invalid or expired authentication challenge` response. An old gateway returns a different error; an unavailable gateway or unknown reply refuses publication. No real account, password, token, broker session or recovery code is used by this proof.

All pre-existing `frontend_only_release_compatible` requirements remain in force: Git ancestry, full backend tree/mode identity, immutable critical frontend API contract identities, path allowlist and exact loaded release-manager source SHA. This is not a broker-execution authorization.

## Verification

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest -q scripts/tests/test_frontend_only_promotion.py
```

The test suite includes synthetic HTTP response scenarios, rejects the old gateway pre-auth text, wrong statuses and unavailable gateway, and verifies unknown `scripts/serve_frontend.mjs` edits remain blocked.

## Publication

Only the Ubuntu operator can verify live `127.0.0.1:5180`, current backend and running Cloudflare alias. Once the remote main SHA and existing broker/WEB service ownership are verified, allow the normal immutable publisher to stage/build and atomically promote the UI with **no broker backend restart**, retaining all existing live-entry HALTED/SAFE_MODE protections. The one-shot `scripts/promote_prebuilt_ui.sh` requires an *already staged* complete candidate; it never builds missing assets. The full `CommittedFrontend.publish()` method may build a missing candidate inside the canonical manager, subject to disk, source and compatibility checks. Do not manually copy local `dist` over the public release or bypass the compatibility proof.

A GitHub merge does not establish production publication. Verify both the local and public `__sterling_web_health.release_commit` after the operator's publisher completes and separately test real iPhone Safari MFA enrollment without exposing QR or secret material.
