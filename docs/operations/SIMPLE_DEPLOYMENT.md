# Sterling routine deployment — private development

Owner-directed 2026-12-05. Applies across Sterling, not Sterling V2.

## Normal operation

One-time upgrade on the Sterling host:

```bash
cd -P ~/Sterling
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
bash -c "$(git show origin/main:scripts/deploy.sh)" -- --install
```

The installed user systemd timer and manual `bash scripts/deploy.sh` call the
same oneshot worker, which fetches and executes the current canonical script.
The worker also serializes direct poll invocations with a worktree-scoped
advisory lock; normal callers should use the oneshot service. Do not run the internal
`--poll` worker directly. `bash scripts/deploy.sh --status` is observational.

Deployment bootstrap fetches, the worker, publication and merged-branch cleanup
share `sterling-publication.lock` in the common Git directory. This protects
remote-tracking refs shared by linked worktrees as well as checkout mutations.
Re-enroll an existing host with `bash scripts/deploy.sh --install` to load the
serialized bootstrap entrypoint. Busy workers defer to the next timer cycle.

Use `bash scripts/publish.sh` from a development worktree to publish changes.
The deployment worker follows main, uses normal Git fast-forward operations,
restarts a changed or inactive backend, and lets the existing presentation
supervisor build and promote the frontend. A backend identity observation is
used only to decide whether a restart is necessary, not to certify health.
When the existing manager is not enrolled or its source has changed, existing
publisher enrollment/activation mechanics still apply. The publisher retains
its internal immutable build checks, atomic promotion and configuration
protection; these are not optional certification gates.

## Deferred development gates

Do not add a time-of-day or market-hours cutoff. This applies equally to
manual commands, agent-generated wrappers, publication and automated timers.
Offline strategy evaluation and regression tests are independent activities:
missing captures, unproven profitability or incomplete certification must not
block routine private-development code delivery. Report their status separately.
Use the canonical deployment command instead of generating new gated workflows.

Routine delivery does not require broker inventory/authentication/flatness,
local managed position or intent counts, SAFE MODE or HALT proof, a durable
storage probe, an additional certification lock, clean checkout/source parity audits,
dependency/schema manifest comparison gates, local/public health verification,
CI, tests, independent review, full backup capture or restore drill.

Actual Git conflicts, storage failures, missing dependencies, required migrations,
service failures, build errors and publisher failures cannot be made successful
by removing a preflight. The script does not force reset, delete local changes,
repair disks, install unreviewed dependencies or automatically apply destructive
migrations. The systemd service serializes requests. Existing runtime trading,
authentication, tenant isolation, order protection and live-entry controls are
unchanged. A restart may interrupt position management if real exposure exists.

`SUBMITTED_SHA` means the routine update was submitted, not that the exact
release is running or that health checks passed. Inspect publisher/service
status when needed. Merged branch cleanup remains an independent housekeeping
job and still requires its own exact deployment evidence before deletion.

## Automatic abandoned-index-lock recovery

The deployment worker uses the recovery helper from the fetched target commit,
before checkout, so recovery works even when the installed source is older.
A stable empty regular index lock owned by the deployment user, at least two
minutes old, with no apparent open handle or same-user Git process across two
observations, is moved intact to a unique quarantine under the Git directory.
The worker then continues normally. Recent, nonempty, foreign, linked or
apparently active locks are preserved; the existing timer retries instead of
restarting services or falsely reporting a submitted release. Recovery relies
on Linux process visibility and fuser; arbitrary external writers remain
outside Sterling's advisory lock. A genuine disk or Git error is not suppressed.
Read-only runtime Git commands disable optional index refreshes.

## Before public launch

Restore and validate all deferred requirements listed in
[GO_LIVE_CHECKLIST.md](../operator/GO_LIVE_CHECKLIST.md).
No public-release or live-trading qualification is inferred from a development
deployment.
