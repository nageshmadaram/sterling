# Sterling — Personal GitHub connection (GitHub App OAuth)

Status: **source implementation only — NOT verified or deployed**.

## User interaction

One visible action at `/github?view=setup`:

1. Sterling administrator grants **Show Releases page** under Users → GitHub for the individual user. The same permission is visible under Users → Access → Releases page. Broader Integrations grants do not unlock Releases.
2. User selects **Continue with GitHub**. Sterling issues a 10-minute, one-use OAuth state, PKCE S256 verifier and a secure, HttpOnly, SameSite=Lax callback nonce cookie.
3. GitHub authorizes the individual user's account. The browser returns to the fixed HTTPS callback at `https://www.sterlinghq.me/api/v1/ops/github-connection/callback`.
4. Sterling verifies state, the same-browser nonce, current Sterling Releases permission and GitHub's user identity; it probes `nageshmadaram/sterling` using **that user's access token**, never the App installation token.
5. User returns to the Releases page; connection status displays **Connected as @username**. **Disconnect GitHub** deletes their per-user encrypted token, pending state and in-process repository cache.

An administrator does **not** enter or manage a user's Client ID, private key, OAuth token or credentials. Administrator-managed merge permissions remain distinct, with their own server-side App installation token and immutable head/CI safety checks.

## One-time operator bootstrap (required before anyone can connect)

The **Sterling server operator** (not individual Sterling users) registers/configures a dedicated GitHub App at GitHub Developer Settings:

- Web application callback URL: `https://www.sterlinghq.me/api/v1/ops/github-connection/callback`.
- Application website: `https://www.sterlinghq.me`.
- Enable user OAuth authorization; use an expiring user token (the authorization flow explicitly requests `offline_access` and PKCE).
- Grant only required **repository read-only** permissions: Contents, Pull requests, Actions, Checks, Commit statuses and Metadata, along with applicable organization installation access.
- Install the App into `nageshmadaram/sterling` (and `sterling-v2` only if the tracker is intended to show it). A user's GitHub account must already be able to read the private repo; authorizing the App cannot create private repo membership.
- Store **GitHub App Client ID** and **Client Secret** in the backend service's protected environment, NOT in frontend code, GitHub commits, chat, a command line, a browser field or URL:
  - `STERLING_GITHUB_CLIENT_ID`
  - `STERLING_GITHUB_CLIENT_SECRET`
- Existing `STERLING_SECRET_KEY` must be a strong, persistent, non-default encryption secret (at least 32 characters). Check backup/restore readiness and key retention; losing it invalidates saved OAuth records.
- Plan any backend restart and session validation as a separately authorized operator change; do not interrupt protective broker monitoring, cancel/recreate orders or enable live execution for this integration.

No `.pem` file is required for ordinary user authorization. An App private key may still be separately required for pre-existing **administrator-only PR merges**, which this feature does not change or grant to ordinary Sterling users.

## Authorization and threat controls

| Boundary | Safeguard |
|---|---|
| Page visibility | Dedicated `releases` section visibility, admin-controlled; `integrations` grants do not authorize GitHub OAuth |
| GitHub authorization | Per-user PKCE S256, random state, encrypted pending record, 10-minute expiry |
| Callback | Exact fixed HTTPS callback; one-time state and secure browser-bound nonce cookie |
| Session changes | Re-check live Sterling role/grant during callback before token storage |
| Token storage | `github_delivery._seal` encryption; `oauth_auth` namespace separate from retired device tokens |
| GitHub private data | User-specific bearer token only; no App installation token fallback |
| Access token refresh | Encrypted rotated refresh token; fail closed if malformed/expired |
| Administrator-only merge | Existing separate permission and installation-token controls |
| Revocation | Deny further API fetches when Sterling visibility is revoked; user-side disconnect clears OAuth and retired tokens |
| CSRF and redirects | POST start with Sterling auth; callback bound to nonce; frontend accepts only GitHub's exact OAuth endpoint with expected PKCE/client/callback |
| Simulation | Configuration mutation forbidden in simulated tenant |
| Data provenance | PR, CI, compatibility, release and cloud publication statuses remain unverified until exact provider/host evidence |

## Verification checklist before backend deployment

1. From the exact commit, run `python -m pytest -q backend/tests/test_github_user_oauth.py backend/tests/test_configuration_policy.py backend/tests/test_pull_request_report.py backend/tests/test_github_delivery.py backend/tests/test_github_app_connection.py backend/tests/test_github_release_control.py backend/tests/test_release_tracker_index.py` with the repository's configured test Python environment.
2. Run `cd frontend && npm ci --no-audit --no-fund && npm run build && npx vitest run src/components/github/__tests__/GitHubAccountConnection.test.tsx src/components/kite/__tests__/ReleasesWorkspace.test.tsx src/components/admin/__tests__/Administration.test.tsx`.
3. Run 390px Chromium Playwright for `e2e/mobile-overlays-pr-report.spec.ts` (in a dedicated test server with synthetic connection callbacks). Manually test Chrome Android, iPhone Safari and browser Back/Return on /github.
4. Negative acceptance: member lacking Releases permission (including one holding broad Integrations grants), disabled user, simulated tenant, expired/replayed/missing/wrong cookie, denied GitHub authorization, wrong GitHub repo membership, revoked grant during callback, revoked or stale user token, missing server Client Secret, concurrent start, and failed refresh. No token, identity or external error should leak through the browser.
5. Confirm regular Sterling users cannot configure App secrets, merge a PR, request a deployment or read another user's connection or repository cache. Confirm existing admin merges still require separate explicit authorization.
6. Deployment must be a separately approved, exact-commit frontend **and backend** compatible release. Backup and restore evidence, rollback, uptime and broker-flatness/protective-monitoring safeguards remain in force. Keep SHADOW/SAFE_MODE and live broker routing restrictions unchanged.

## Delivery

Feature branch `feat/github-user-oauth-20261120`, based on mobile Releases navigation fix `fix/releases-mobile-navigation-20261120`. No production config or backend service changed in this code review session. Any browser UI showing `Continue with GitHub` before the new backend code is deployed is NOT a functioning connection.

Do not publish a frontend-only fragment of this feature against the old backend; old backend returns HTTP 410 for personal authorization start.

## Screenshot regression — administrator/user UI

The older production frontend at `3778f3e991d142a2a2fd47853c60fca9c35707d3` still shows `GitHub & integrations → Allow GitHub viewing`, `admin-managed connection`, and `Connect GitHub once`. That is **expected for the old deployment** and is not proof that this feature reached production. The new branch replaces all three surfaces: the administrator's selected-user GitHub tab has a dedicated **Show Releases page** switch (not for administrators themselves), the detailed Access editor labels `releases` as `Releases page`, and both the unified Releases connection and nested delivery details render the personal **Continue with GitHub** component. These changes must be released with the new OAuth backend; a frontend-only publish will not work against old HTTP 410 authorization routes.

## Read-only operational preflight (before any backend restart)

At the existing Zenbook checkout, fetch the candidate's exact immutable SHA.
Run the preflight from the checked-out Sterling root using `git show <SHA>:scripts/check_github_oauth_rollout.py | python3 - <SHA>`.
It is a read-only local check: reports booleans for client ID, client secret and encrypted-storage key but **never logs their values**. It reads the conventional systemd `~/.config/sterling/sterling.env` and `backend/.env` sources as literal key-value pairs; no environment file is sourced/executed. Both files must be nonsymlink regular files and private (recommended mode `0600`; the script rejects any group/other permission bits).

The preflight validates an exact candidate source, the fixed public GitHub callback, running backend PID and SHA, an exact four-file runtime and six-file backend regression-test GitHub auth delta, active backend health, protected prospective configuration and 2 GiB free disk. It **does not prove** the running process currently has new env vars, the registered GitHub App exists or has the required repository permission, or a safe restart. It cannot certify broker flatness, current protective orders, SAFE_MODE, HALT, backup/restore, independent approval, provider OAuth, or Cloudflare publication.

Use `CONFIGURATION_PREFLIGHT_PASS` only as **permission to proceed with the separately reviewed maintenance gates**; it is not a deploy approval. A blocked result means leave Sterling's backend untouched. Existing SAFE_MODE/kill-switch and live broker restrictions must remain.

### Safe setup for the server operator

Create/register the GitHub App once in the GitHub account settings, add the exact HTTPS callback above and install the App into `nageshmadaram/sterling`. Securely write the **Client ID** and **Client Secret** to the protected backend service environment file (prefer `~/.config/sterling/sterling.env` mode `0600`) using a trusted local editor, not chat, terminal `echo`, CLI arguments, screenshots or source control. Preserve existing settings and permissions; do not overwrite the whole file.

This affects the NEXT backend process start, not the currently running process, so configuration present on disk is not verification of running configuration. The official maintenance runbook `docs/operations/MAINTENANCE_RELEASE.md` requires flatness, broker inventory, backups, isolated restore, SAFE_MODE/HALT and protected monitoring before authorizing a backend restart. Do not circumvent it for this integration.


### Preflight backend-delta false positive — resolved in source

The 20 November Ubuntu preflight against candidate `2e0827e5446c065316cc9521802022c22fa02c4e` reported `BLOCKED change_scope_limited_to_github_auth`. Comparison from running backend `da35478086d324173b2033c01e79681c234f8845` to that candidate showed four reviewed OAuth runtime paths **plus six reviewed backend regression-test paths**, and no unrelated backend runtime path. The old preflight compared ALL `backend/` paths to the four runtime source paths, inadvertently rejecting its own tests.

The revised `scripts/check_github_oauth_rollout.py` now requires the **exact** set of four runtime paths and six regression-test paths. It refuses any additional backend path, and also refuses a missing expected path. `scripts/tests/test_github_oauth_rollout.py` enforces these boundaries; `scripts/verify_github_personal_oauth.sh` executes it in the disposable source tree. Do not modify the expected allowlist just to get deployment approval: investigate any future source difference.

The same Ubuntu preflight reported **missing/invalid Client ID and missing Client Secret**. The server operator must register/configure the GitHub App once, with the exact callback, using protected configuration, then rerun preflight. Presence-only local checks do not establish real provider authorization. No production promotion until backend maintenance and provider gates pass.

## OAuth maintenance evidence observer (read-only, not a restart gate)

The 20 November operator doctor reported local managed positions=0, unresolved intents=0, and external broker exposure=none. It also reported a previously recorded SAFE_MODE reason `OperationalError: disk I/O error` while the regular database check was `ok`, and `restore_check: never restore-checked`. The database implementation in `backend/app/services/db.py` intentionally keeps a durable `STORAGE_UNAVAILABLE` SAFE_MODE trigger after a later successful reopening. A historical reason alone cannot prove the disk is currently failing.

To collect evidence without opening SQLite, querying the broker, restarting services, changing a safety switch or exposing credentials, run from the existing Sterling host:

```bash
cd "$HOME/Sterling"
SHA="<exact-current-PR-head-SHA>"
git fetch --no-tags origin refs/heads/feat/github-user-oauth-20261120:refs/remotes/origin/feat/github-user-oauth-20261120
test "$(git rev-parse origin/feat/github-user-oauth-20261120)" = "$SHA"
git show "$SHA:scripts/inspect_oauth_maintenance_evidence.py" | python3 -
```

The observer uses Sterling's existing read-only status command, reads SAFE_MODE JSON and the newest backup's stored manifest, samples at most 2,000 recent backend journal lines **without printing their contents**, and estimates disk reserve after one backup-sized restore. It neither opens the trading database nor performs an actual restore. Only stored `restore_test_status=PASSED` is reported, not independently reverified. A sample with zero journal errors does **not** prove storage integrity, and an estimate is not guaranteed restore headroom.

**Do not clear SAFE_MODE to make `doctor` green.** The dedicated `maintenance_release.blockers` already treats authenticated token age, trading funds, market ticks and the registered broker-entry IP as nonconditions for OAuth maintenance. It still requires independently verified managed flatness, all-account readable broker inventory without active automation, initialized durable global HALT, active SAFE_MODE, successful isolated restore of backup matching the running backend SHA, and safe release/rollback evidence. A token expiry that prevents inventory verification yields **unknown inventory**, not an automatic waiver.

If the observer reports unverified restore proof, the separately authorized operator should use `scripts/sterlingctl restore-check` only after confirming sufficient physical space for a full isolated restore and preserving the immutable backup. That command writes only isolated restore and proof-manifest evidence; it is **not a read-only observation**. `maintenance-check BACKUP_DIRECTORY RESTORE_DIRECTORY` independently verifies current broker inventory and the protected restart gates, and only explicit `maintenance_restart_allowed: true` can support subsequent reviewed deployment. A failed or inconclusive check means leave the trading backend unchanged.
