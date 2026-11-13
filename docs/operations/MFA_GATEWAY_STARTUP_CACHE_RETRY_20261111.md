# MFA frontend release: startup gateway proof must be re-evaluated

## Verified failure (11 November 2026)

The operator's Zenbook started a reviewed, SHA-pinned `sterling-web.service` using mobile MFA release `91dad760b7c22e70ea8bf7b15589b8df9ae6baad` while the trading backend was serving runtime SHA `258dbe8b3a9eadfb6d52dfb5791bfd547d157e8a`. The independent preflight passed the complete immutable-source frontend compatibility proof. `sterling-web.service` restarted cleanly, retained public `release_commit=258dbe8b3...`, and reported `release_error=BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND`. No broker backend restart was performed.

Code-root cause: `Stack.run()` calls `CommittedFrontend.publish()` **before** it starts the local Node gateway on port 5180. The exact reviewed PR #615 gateway attestation in `frontend_only_release_compatible()` therefore fails if no old gateway is listening. That function was decorated with `@functools.lru_cache(maxsize=64)`, which caches the false result for `(target_ui_sha, running_backend_sha)`. Later background release checks re-use the failed cache entry even when the gateway is healthy. Caching a true result is also unsafe, as it would allow later promotion without reattesting a now-changed or unavailable gateway.

## Fix

Remove the cache of the full dynamic compatibility function. The Git identity, complete backend source snapshot, exact client contract, reviewed gateway blob hashes, live invalid-challenge HTTP attestation and path-scoped allowlist still run for **every** publication attempt. They remain fail-closed; no safety gate is weakened, and no backend or trading files change.

Two regression tests with synthetic immutable Git histories and a simulated gateway attest that:

1. Gateway unavailable at startup rejects publication and leaves the old release pointer untouched.
2. Once the gateway becomes available, the **same manager process** can verify the target and atomically promote it; there is no broker restart.
3. A later gateway failure invalidates a previously successful attestation instead of reusing cached approval.

Run tests with:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m pytest -q scripts/tests/test_frontend_only_promotion.py
```

The changed source is only `scripts/sterling_stack.py` and isolated tests/docs. Review branch is based on the previously approved mobile MFA UI SHA, so no later changes to backend, TV/radio host template, or broker execution are included.

## Safe operator rollout

A running immutable SHA-pinned presentation manager is loaded into its Python process at start. Changing an on-disk file while it is running cannot correct the cached state. Use a **new immutable commit and `.sterling-web-<SHA>.py` file** and switch **only** `sterling-web.service` to it through an explicitly reviewed systemd override. Preflight the actual backend runtime SHA and live gateway evidence *before* any service change. Preserve a private backup of `backend/.env` and the previous systemd drop-in. Pin the new `STERLING_PUBLISH_REF` to the reviewed release branch, set `STERLING_PUBLISH_FETCH=0`, and restart only the presentation service. Do not touch/restart `sterling-backend.service`; do not force-unlock the presentation manager or publish concurrently. Keep `SAFE_MODE`, HALTED and all broker execution protections unchanged.

The web gateway and named Cloudflare tunnel will restart briefly. Publication is verified only if the **local and public** `__sterling_web_health.release_commit` equal the new pinned release commit, `backend_runtime_sha` remains unchanged, and `release_stale=false`. If the new frontend does not publish, retain the old published version and collect the sanitized `Frontend-only compatibility BLOCKED: ...` line from the web journal. Do not force-advance the atomic pointer or remove the gateway proof.
