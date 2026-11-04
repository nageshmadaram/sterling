# Unblocking static frontend publication without restarting the trading backend

**Scope:** presentation only; no broker-session restart, no live-execution approval.

## Root cause (3 November 2026)

`scripts/sterling_stack.py` previously treated *every* newer frontend commit
as incompatible with an older running backend. With `origin/main` deployed as
isolated static assets and the backend remaining on its boot commit, the
publisher could build successfully then reject its own build with
`BACKEND_OLDER_THAN_UI_UPDATE_AND_RESTART_BACKEND`. The last known public
release was `9177333d1981`, while reviewed main advanced with UI changes.

The old error handler also tried to restart the broker backend automatically,
including through a permissive health preflight. That path is removed.

## New fail-closed admission

The publisher accepts a newer frontend *without* changing the backend only
if it can prove all of the following using **immutable Git objects**:

1. The running backend reports a usable, known SHA.
2. That SHA is a strict ancestor of the target frontend SHA.
3. The entire committed `backend/` tree is byte-identical at both SHAs.
4. Critical client integration files are byte-identical:
   `frontend/vite.config.ts`, `frontend/buildBackendFingerprint.ts`,
   `frontend/src/utils/api.ts`, and
   `frontend/src/appearance/preferences.ts`.
5. Every changed path is inside `frontend/`, `docs/`, `.github/`, or
   the explicitly reviewed non-backend publisher/test/secret-scan helper list.
6. If the supervisor implementation changes, its committed blob must match
   the exact supervisor source loaded at process startup.
7. The immutable frontend build is present, carries the exact target SHA in
   both release metadata files, and the original no-rewind / atomic pointer
   safeguards pass.

A missing commit, divergent history, modified backend runtime source,
changed client transport contract, unreviewed server-side script or
unverifiable status **must block**. This tree comparison does not establish
broker go-live readiness or the completeness of higher-level API semantics.
A frontend feature requiring a new backend endpoint or payload must still be
deployed through the controlled backend upgrade process.

## Recovery for an existing older presentation manager

An old running Python manager cannot automatically pick up changes to its
own source code from a Git fetch. However, it can continue serving the same
release symlink after a separate, isolated one-time promotion.

On the **Zenbook** in the existing `~/Sterling` directory, a reviewed operator
can run:

```bash
cd ~/Sterling || exit 1
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
bash -c "$(git show origin/main:scripts/promote_prebuilt_ui.sh)"
```

The script itself fetches `origin/main`, loads the exact reviewed publisher
from the Git object into a temporary file under `scripts/`, verifies the
running backend SHA and the frontend-only source proof, validates both build
metadata files, and atomically switches the existing `.runtime/stack/published`
pointer. It does not modify the working checkout, backend service, database,
broker session, manager PID, or Cloudflare tunnel.

**Prebuilt assets are mandatory.** The one-shot path refuses to start a new
build because it must not compete with a running manager's staging directory
or exhaust disk needed by broker logs and protection state. If the target
immutable build does not exist, it stops and leaves the last good release
online; the manager's build logs and storage headroom require inspection.

This is an **operator command**, not a claim that this assistant ran it.
Do not call `systemctl restart sterling-backend.service` merely to update
the UI, and do not enable `STERLING_PUBLISH_ALLOW_BACKEND_SKEW`.

## Verification

The one-shot command returns `target_sha`, `published_sha`,
`backend_restarted=false`, and independently fetched `local_sha` and
`cloudflare_sha` with verification booleans. Do not consider the deployment
published on mobile until both externally fetched assets equal the same
expected release SHA. The runtime publisher may also need a status polling
cycle to refresh its displayed `release_stale` field.

```bash
./sterling.sh status
./sterling.sh urls
python3 -m pytest -q scripts/tests/test_frontend_only_promotion.py
```

Running the unit tests on a separate checkout does not modify the broker.
A static frontend update must never be used as evidence of live trading
authorization, account flatness, or protective-order coverage.

## Further publisher interlocks (4 November 2026)

- A previous publication must be an ancestor of the target `origin/main`.
  A merely shared merge base is not sufficient; rewinds and divergent
  replacements remain blocked.
- A cached release must revalidate both SHA-bound metadata files before
  promotion, even when its `index.html` exists.
- `STERLING_PUBLISH_ALLOW_BACKEND_SKEW` cannot bypass the backend proof
  on the automatic publisher. Keep the backend running, inspect the named
  compatibility rejection and use the reviewed one-shot recovery process.
- An existing running manager does not hot-reload its own Python source.
  Reusing it with `./sterling.sh up` cannot install a new publisher gate.
  The one-shot reviewed recovery script is the supported presentation-only
  path; local, dev and Cloudflare SHA parity must still be verified.

## Presentation-only diagnostics and ancestry hardening (4 November 2026)

An already-running presentation manager retains its Python implementation.
Reinvoking `./sterling.sh up` may reuse that manager, not install a new
compatibility check. The reviewed, one-shot recovery above loads the publisher
from immutable `origin/main` and preserves the broker backend.

The automatic publisher now refuses any `origin/main` target that is not
a descendant of the active published SHA, including targets with a shared
Git merge-base. If the reported compatibility code is the historical
`BACKEND_OLDER_THAN_UI_UPDATE_AND_RESTART_BACKEND`, treat it as a
compatibility-proof failure, **not** an instruction to restart trading.
Check the one-shot command's exact proof result and independently verify
the SHA served by local, dev and Cloudflare URLs.
