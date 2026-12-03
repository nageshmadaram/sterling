> **Mandatory feature-branch lifecycle — owner-directed, 2026-12-03.** `main` and `dev` are the only permanent development branches. After a feature/fix/ops branch has been merged into canonical history, `dev` is synchronized, and its changes are verified deployed to production, delete the merged branch from origin and any safely removable local copy. This is part of completing every deployment, not a separate approval or backup job. Never delete `main`, `dev`, tags, explicitly retained recovery/archive refs, a checked-out branch, or a branch with commits not reachable from the deployed revision and both canonical branches. Do not delete on merge alone or on a failed/unverified deployment. Use the routine post-publication cleanup in `scripts/cleanup_merged_branches.py`; report deletion failures separately without rebuilding or restarting services. Squash/rebase or otherwise ambiguous history requires proof of equivalent integration before deletion; do not force-delete unique work.

> **Project-wide routine deployment — owner-directed, 2026-12-03 (current).** Use `bash scripts/deploy.sh` for private-development releases. Once the host is enrolled with `bash scripts/deploy.sh --install`, pushes to canonical `main` are followed automatically. No mandatory PR, independent review, CI/CD checks, test suites, full backup, restore drill, recovery receipt or release certification is part of the routine path. Keep existing tests and backups; schedule recovery independently. Report checks as NOT RUN rather than fabricating passes. Build and actual publication verification are necessary to deliver runnable code. Compatible UI updates do not restart the backend; routine backend restarts require fresh broker flatness, no active automation, durable HALT and SAFE MODE. Dependency installation, explicit schema migration and service-unit changes retain their technical procedures. Never waive live-entry authorization, order protection, tenant isolation, or authentication. See [routine deploy policy](docs/operations/SIMPLE_DEPLOYMENT.md). This rule supersedes conflicting earlier routine-deployment instructions, not live-trading or customer-launch rules.

> **Development fast-track — owner-directed, 2026-12-02.** The project is in private development. [Current development release policy](docs/operations/DEVELOPMENT_FAST_TRACK.md) supersedes conflicting mandatory contributor process in this document. Tests, TDD, CI/CD, independent PR review, work-record hooks, and mandatory PRs are optional for development delivery; do not run them by default. Preserve test definitions and historical evidence for restoration before customer launch. Never claim unexecuted checks passed. This changes delivery procedure only; no live broker orders, authentication/tenant isolation, runtime risk controls, recovery safeguards, or customer release authorization are waived.

# Deployment

Sterling is a live-money trading app. Connecting a Kite account does not, by itself,
authorize new real-money orders: `STERLING_LIVE_EXECUTION` defaults to disabled
when unset or blank, and independent runtime safety checks also apply. Explicitly
enabling new entries can place real orders; read the first-day section before
considering that change.

## Publishing a backend-compatible media release while main has newer MFA code

When `origin/main` contains changed backend runtime modules, the normal
frontend-only release gate correctly rejects it. A reviewed, immutable
presentation commit may be published without changing the backend by pinning
an approved remote release ref. The one-command operator helper:

```bash
cd ~/Sterling && git fetch --no-tags origin main && \
  bash -c "$(git show origin/main:scripts/deploy_backend_compatible_media.sh)"
```

The currently approved media UI source is
`56e9300fa23a6b33861dcb99431a8c5e3cf7f077`. Its frontend includes the TV/Radio
redesign and its backend matches the running backend observed on 2026-11-12.
The script requires exact broker-backend identity, independently stages and
verifies both build identity files, preserves untracked data and backups, and
pins the public web manager to a static reviewed release branch. It restarts
only the web supervisor, verifies the local and public Cloudflare release
SHAs, and attempts a web-only configuration rollback if activation fails.
This does NOT deploy the newer MFA backend changes on `origin/main`, and does
NOT change safe mode, broker protection or trading authorization.

## One-command presentation releases (including TV/Radio)

Use the reviewed `scripts/deploy_presentation.sh` from `main` on the host that
currently runs the Sterling services. If your local checkout predates the script:

```bash
cd ~/Sterling
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main && \
  bash -c "$(git show origin/main:scripts/deploy_presentation.sh)"
```

When the active web service is pinned to an obsolete release branch, the
wrapper installs a SHA-pinned reviewed web supervisor, enrolls the static
publisher to origin/main, and restarts **only sterling-web.service**. This
briefly interrupts presentation and Cloudflare transport, but never restarts
sterling-backend.service or authorizes new trades. The activation refuses to
change an unrecognized systemd service or a named Cloudflare domain it cannot
prove will remain stable. This step is not needed when the service already
follows origin/main.

The one-shot publisher requires a prebuilt release. When it is missing,
`scripts/stage_immutable_ui.py` extracts exactly the requested Git commit into
a separate temporary frontend tree, runs `npm ci` and the production build,
verifies both committed build identities, and stages that artifact without
changing the published pointer. It does not depend on an older pinned manager
building the release or share its `committed-source` directory. Failure leaves
the public app unchanged; diagnostics are in
`.runtime/stack/isolated-stage-build.log`.

This command preserves untracked data and a running broker backend, requires
a clean tracked `main` checkout, fast-forwards only, and promotes the committed
frontend. It permits *only* the backend-served `tv.html` and `radio.html` files
to change without restarting trading, because the unchanged authenticated
media endpoint rereads these templates on each access. The publisher verifies
the exact installed HTML blobs, process ownership, protected frontend/API
contracts, reviewed gateway and immutable build identity. The Cloudflare URL
is unchanged. A backend Python, dependency, trading, authorization or unknown
source change remains a hard stop: use a separately reviewed backend rollout.
A failed UI promotion leaves the previous published frontend online and
reports the blocker; do not change service protection or remove untracked files
to force a release.

## Automatic frontend publication from `main`

The Sterling presentation supervisor follows `origin/main` with a bounded
poll (~15 seconds, plus Git fetch and build time) when
`STERLING_PUBLISH_REF=origin/main` and `STERLING_PUBLISH_FETCH=1`.
`scripts/enable_remote_ui_updates.sh` enrolls those settings once;
the running presentation manager must have loaded them. The
`publisher_config_loaded` status field tells you whether it did.

On every new fast-forward main commit, the publisher extracts **only committed
frontend files** into an isolated build directory, compiles with the immutable
target SHA, verifies the build/changelog identity, and atomically promotes the
release pointer. Port **5180** and the active **Cloudflare** URL both use that
pointer, so they cannot intentionally serve different releases. Each connected
browser checks the serving gateway's build SHA and reloads automatically when
idle, without interrupting media playback, pending writes or unsaved drafts.
The URL does not change just because the frontend build changes.

A failed build, failed fetch, network outage or insufficient **2 GiB** disk
reserve leaves the last working frontend online and retries automatically.
`./sterling.sh status` reports `release_commit`,
`release_target_commit`, `release_update_pending`,
`release_failure_reason`, `release_error`, and `release_stale`
on supervisors that include the latest instrumentation.
`./sterling.sh urls` reports the same public build target and error status.
Never bypass storage headroom or replace an active frontend symlink by hand.

**Important boundaries:** port **5174** is an intentionally separate local
Vite development tree. It is **not** the published app and cannot be remotely
rewritten without risking uncommitted work. Use 5180 or Cloudflare to view
automatic releases. Backend, broker, database and strategy changes on main
are **not** deployed by the frontend publisher and require their own controlled
operator process. Auto-update does not authorize live trading.


## Web supervisor identity and versioned systemd deployments

The Sterling web service may deliberately execute an immutable script named
`scripts/.sterling-web-<full-commit-SHA>.py`, rather than
`scripts/sterling_stack.py`. Both are valid **presentation** supervisor
layouts. The status CLI recognizes a pinned manager only when Linux process
identity proves its UID, exact Python script/cwd under this checkout, and
a live `run` process. An obsolete PID, symlink, unrelated script, or
wrong checkout fails closed. Status exposes `manager_script_kind` and
`manager_source_sha` separately from `release_commit`.

A pinned supervisor is intentionally **not automatically upgraded** by an
`origin/main` fetch: a new frontend release cannot silently replace
supervisor code, and a changed backend cannot be deployed through the
frontend-only publisher. The pin identifies supervisor provenance, not
the backend version or an approved production release. A manager can be
healthy while `release_stale=true` due to a required backend upgrade.

For a systemd-managed web process, use the reviewed
`sterling-web.service` lifecycle. Do not run a competing
`./sterling.sh up` to replace it: the CLI refuses to terminate an owned,
active systemd manager because systemd would respawn it. Verify with:

```sh
systemctl --user show sterling-web.service -p MainPID -p ExecStart -p ActiveState
./sterling.sh status
./sterling.sh urls
curl --fail --max-time 5 http://127.0.0.1:5180/__sterling_web_health
```

Only a reviewed service-unit update and a presentation-only service restart
may change the pinned supervisor. Do not change the backend service, disable
compatibility checks, or claim deployment from systemd's `active` state alone.
Validate local gateway ownership, public HTTPS, and release SHA parity
independently. Historical `No space left on device` errors require fresh
block/inode preflights; they are not evidence that the current disk is full.

## Local development

```bash
make setup        # python venv + pip install, npm install
make backend      # uvicorn main:app --reload --port 8000
make frontend     # vite dev server (port 5173)
```

Backend venv lives at `backend/.venv`; all make targets use it. `make clean` only
removes caches; it never touches the database.

## Docker

Production compose is fail-closed. A fresh deployment requires distinct
encryption/JWT secrets plus a bootstrap admin password before Compose will start.

```bash
export STERLING_SECRET_KEY="$(openssl rand -hex 32)"
export STERLING_JWT_SECRET="$(openssl rand -hex 32)"
export STERLING_ADMIN_USERNAME="admin"
export STERLING_ADMIN_PASSWORD="<set-a-strong-unique-password>"
export CORS_ORIGINS='["https://your-sterling-host.example"]'

make docker-up      # docker compose up --build -d
make docker-logs    # follow logs
make docker-down
```

Do not reuse the two generated secrets and do not commit them. For managed
deployments, inject them from the platform's secret store.

`docker-compose.yml` builds the backend from `backend/Dockerfile` and the frontend
from `frontend/Dockerfile`. The backend host port is bound to `127.0.0.1:8000`;
reach the API through the frontend reverse proxy or a separately configured
authenticated, TLS ingress, never by exposing the backend port.

## Host install (systemd)

`deploy/sterling.env.example` is the template for `~/.config/sterling/sterling.env`
(mode 600, outside the repository). `deploy/systemd/` holds the service and its
liveness watchdog. Full steps: [docs/operator/LIVE_RUNBOOK.md](docs/operator/LIVE_RUNBOOK.md).

## Live execution settings

| Setting | Meaning |
|---|---|
| `STERLING_LIVE_EXECUTION` | **Master permission for new entries.** Unset or blank defaults to **off**. `true`, `1`, `on`, `yes` or `enabled` explicitly permits entries only if every independent safety gate passes. `0`, `false`, `off`, `no`, `disabled` and unrecognized values block new entries. Exits, protection and reconciliation must remain available. Restart to apply. |
| `STERLING_LIVE_MINIMUM_MAX_LOTS` | Cap on lots per entry; defaults to `1`. Keep `1` for the separately authorized first session. |
| `STERLING_LIVE_MINIMUM_DAILY_LOSS_INR` | Realised loss at which new entries stop for the day. Default: the account's daily-loss hard halt (1,500 INR). |
| `STERLING_LIVE_MINIMUM_GROSS_EXPOSURE_INR` | Optional ceiling on capital deployed at once. Default: broker-verified capital. |
| `STERLING_LIVE_MINIMUM_MAX_DEPLOYED_PCT` | Share of verified capital that may be deployed (1 to 100, default 100). |

A limit that is set but unusable (not a number, zero, negative) refuses entries
until fixed; it is never silently replaced by a default.
`STERLING_FAMILY_MODE` is retired: leave it unset. The release allows SuperTrend,
Snapback, Gamma Unwind and individually armed Price Rules, subject to each
strategy's own authority and the common safety interlocks.

New live entries also require independently reviewed, current-SHA release and
lane evidence. Turning the master setting on does not satisfy those gates. See
[implementation and acceptance](docs/operations/IMPLEMENTATION_20261026.md) for
the evidence register, remaining blockers and controlled certification process.

## Environments

- Set `ENVIRONMENT=production` and real `CORS_ORIGINS`.
- Enable `LOG_JSON=true` in production ([OBSERVABILITY.md](OBSERVABILITY.md)).
- Kite API credentials come from the environment (`KITE_API_KEY`,
  `KITE_API_SECRET`) or the Kite settings screen, never from the image. Accounts
  are always live; a leftover `KITE_*` mode flag from an old environment file is
  ignored (the startup log says so).

## Persistence

State is SQLite. The main database is the file named by `STERLING_DB_PATH`
(accounts, order journal, positions, configuration). The file name is historical;
keep it so an existing installation finds its state, and never point a service at
a new empty directory and call it flat. Back it up with
`./scripts/sterlingctl backup` and prove it with `./scripts/sterlingctl restore-check`
([docs/operations/BACKUP_AND_RESTORE.md](docs/operations/BACKUP_AND_RESTORE.md)).

## Health and readiness

`GET /health` is the container liveness endpoint; it reports `environment` and
`live_execution` (false only while the kill switch is engaged). Production startup
is the configuration gate: invalid encryption/JWT posture, unreadable credential
state, or a missing bootstrap identity on a fresh database aborts startup.

## First boot on an existing database

On boot Sterling converts any stored Kite account that an older build left in a
non-live mode into a live account (same id and API credentials; sessions and the
broker identity binding are cleared). It does so only when no position or journal
intent is open for that account, and writes an audit row. If it is not safe, the
account is left alone, an error is logged and a critical alert is sent.

- The pre-Kite position table is ignored: nothing in the product writes it, so its
  rows are not broker exposure.
- After conversion the account is disconnected. Log in to Kite from the Sterling
  UI; that login binds the account to your Zerodha identity.
- `GET /api/v1/ops/live-status` shows `NO_LIVE_ACCOUNT` until a live account exists.

## First-day checklist

1. `STERLING_SECRET_KEY` and `STERLING_JWT_SECRET` are distinct, random, 32+
   characters from the secret store; a bootstrap admin exists.
2. `CORS_ORIGINS` lists only real frontend origins.
3. **Keep `STERLING_LIVE_EXECUTION=false` during installation, broker verification,
   recovery drills and release certification.** Configure
   `STERLING_LIVE_MINIMUM_MAX_LOTS=1` and a loss budget authorized by the account
   owner before separately considering live entry permission. Leave SuperTrend
   and Gamma `execution_lots`/`max_lots` at 1. Enabling entries is a distinct,
   explicitly approved decision, never part of routine first boot.
4. Supertrend has `max_daily_loss_pct` set and `stop_mode` is `broker` or `both`;
   Gamma intraday uses `broker` or `both`.
5. Kite login done (it expires daily at 06:00 IST), `/health` answers, and
   `./scripts/sterlingctl doctor` has no FAIL.
6. A backup exists and `restore-check` passed.
7. You know the three ways to stop entries ([EXECUTION.md](EXECUTION.md)).

## Already-published compatible media UI: no-op

When the web supervisor is already serving the reviewed compatible presentation
commit `ca2098cd95601a402bebb12292644f029884dd80` against running backend
`56e9300fa23a6b33861dcb99431a8c5e3cf7f077`, the standard
`scripts/deploy_presentation.sh` must print `ALREADY_DEPLOYED` and exit
successfully **before** attempting to deploy older UI artifacts or newer
`main` MFA backend Python changes. This is NOT an assertion that all of main
is in production.

The read-only release check verifies the approved immutable release ref, Git
source/contract and installed media file identities, manager and backend
runtime status, and the real local and public health/build SHA endpoints.
Any stale, unknown or mismatched evidence rejects the no-op and continues to
the existing fail-closed release checks. A confirmed no-op does not fast-forward
the local checkout, restart web or backend services, retarget Cloudflare, or
mutate broker orders and settings.

See `docs/qa/PRESENTATION_CA2098_ACCEPTANCE_20261112.md` for the exercised
Chromium/WebKit media acceptance and outstanding physical iPhone validation.
