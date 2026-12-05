# Sterling routine deployment — private development

Owner-directed 2026-12-03. Applies across the Sterling repository, not Sterling V2.

## Normal operation

On the self-hosted production laptop:

```bash
cd ~/Sterling
git fetch --no-tags origin main
bash -c "$(git show origin/main:scripts/deploy.sh)" -- --install
```

One-time enrollment installs a user systemd timer that follows committed main revisions. After enrollment, publish a committed development candidate from an isolated development checkout:

```bash
bash scripts/publish.sh
```

The command creates or reuses a candidate-specific PR where GitHub branch protection requires it, merges the exact candidate without administrative bypass, checks resulting tree and ancestry, and fast-forwards dev. It resumes an already merged exact candidate without creating another PR. A clean candidate worktree is fast-forwarded to the merged revision, ready for subsequent development. It never deploys from the development checkout, force-pushes canonical refs, or silently stashes/discards changes.

Use `bash scripts/dev-worktree.sh engineering/NAME /absolute/path` to create a separate development checkout on the intended mounted filesystem. Choose a destination outside production. Do not use the production checkout for implementation or copy production credentials/databases into development. Uncommitted production source is reported and preserved, not discarded.

The existing host timer follows canonical main automatically. Manual deployment is `bash scripts/deploy.sh`; read-only status is `bash scripts/deploy.sh --status`. The latter reports the latest locally fetched main (not a fresh remote observation), systemd status and recent deployment logs, without triggering a deployment or grabbing its lock. A successful publication means queued for deployment, not verified production.

### Failure and resume behavior

| Condition | Automatic behavior |
| --- | --- |
| Another deployment owns the lock | Poll exits without competing; manual command reports in_progress (exit 75) |
| Health endpoint times out or returns malformed JSON | Up to three bounded observations; no JSON traceback or blind restart |
| Runtime filesystem read-only or durable temporary write fails | Block before fetch/build/restart; report storage error; do not repair or remount automatically |
| Failed managed web service | Start only if configured source matches an immutable Git blob and backend identity remains verified; never start an intentionally stopped unit |
| Known Cloudflare mode with no discovered origin | Retry read-only observation at most three times; reject untrusted origins immediately |
| Broker session expires | Explicit BROKER_AUTH_REQUIRED; next poll retries after reconnection |
| Broker exposure unknown/present, working automation, HALT or SAFE MODE missing | Report specific blocker; never waive restart safety |
| Tracked changes or untracked runtime source in production | Preserve source; move development work to a separate worktree |
| Public verification fails after local activation | Retain installed build and retry exact verification, not a new build |
| Previously verified exact local release | No repeated build or deployment verification; historical public evidence is not a fresh public observation |
| Branch cleanup | Separate throttled systemd job with bounded runtime, exact public proof and expected-head leases |
| Dependency, migration or service-unit changes | Report exact changed paths; use the applicable explicit technical procedure |
| Diverged history or interrupted restart with mismatched source | Preserve history and running services; diagnose/reconcile explicitly, never force-reset |

No procedure can guarantee successful publication when broker credentials, storage, the network, GitHub or the host are unavailable. Automatic retry is for recoverable conditions, not permission to bypass protections. Technical changes and irreconcilable runtime/source mismatch require their own safe remediation. Existing publication notification remains in the web publisher; diagnostic status is available locally and in the service journal, not a new guaranteed Telegram alert for every failure.

## Routine policy

**Private-development release timing — owner-directed, 2026-12-03.** No market-hours or time-of-day freeze applies to development merges, publication, routine deployments, necessary service restarts or release-identity verification while Sterling is in private development with live entry disabled. This supersedes earlier timed release restrictions. It does not waive fresh broker flatness, no active automation, durable HALT, SAFE MODE, kill switch, authentication, tenant isolation, storage/recovery safeguards, or actual build and publication verification. Do not activate live trading. Re-establish an explicit owner-approved operational release-window policy before live-trading authorization or customer launch.

> **Mandatory feature-branch lifecycle — owner-directed, 2026-12-03.** `main` and `dev` are the only permanent development branches. After a feature/fix/ops branch has been merged into canonical history, `dev` is synchronized, and its changes are verified deployed to production, delete the merged branch from origin and any safely removable local copy. This is asynchronous post-deployment housekeeping, not a separate approval or backup job or a condition of successful publication. Never delete `main`, `dev`, tags, explicitly retained recovery/archive refs, a checked-out branch, or a branch with commits not reachable from the deployed revision and both canonical branches. Do not delete on merge alone or on a failed/unverified deployment. Use the routine post-publication cleanup in `scripts/cleanup_merged_branches.py`; report deletion failures separately without rebuilding or restarting services. Squash/rebase or otherwise ambiguous history requires proof of equivalent integration before deletion; do not force-delete unique work.


- No extra discretionary PR gate, independent code review, CI/CD job, automated test suite, repeated certification, backup capture, restore drill or proof receipt solely to deliver a routine change. If GitHub enforces a PR, use the protected publication mechanism; do not bypass or disable branch protection.
- Do not delete or overwrite existing backups, broker configuration, untracked data, tests or historical evidence. Schedule backups independently. This policy does not claim a recovery point exists for each new build.
- Existing immutable frontend publisher performs the necessary compilation and verifies actual release identity. It does not restart an unchanged trading backend. Already published builds are not rebuilt by the timer.
- If backend runtime or frontend/backend contracts change, restart only after fresh broker inventory is known flat, no automation is present, global HALT is durable and SAFE MODE is active. No recovery snapshot is created by the routine script. An unavailable broker observation is not a flat book.
- Explicit schema migration, backend dependency installation and systemd unit changes remain separate technical operations. Data-dependent or destructive changes require an explicit recovery plan. A failed restart leaves live entry subject to its existing fail-closed runtime controls; no automatic destructive rollback is attempted.
- The existing publisher retains only its normal temporary configuration rollback and build artifacts; these are not full backup archives.
- Live-trading approval, security, authorization and customer-launch certification are independent. The routine command cannot activate live entries or clear SAFE MODE.
- Tests and reviews can be requested explicitly, and the full recovery workflow remains available. Never report unexecuted checks as passed.

## Verification status

Repository implementation alone does not enroll or validate the actual host. Run the installation command on the host and observe its output; public verification is required before saying a release is deployed.
