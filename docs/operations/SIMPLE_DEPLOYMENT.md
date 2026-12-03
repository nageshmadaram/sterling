# Sterling routine deployment — private development

Owner-directed 2026-12-03. Applies across the Sterling repository, not Sterling V2.

## Normal operation

On the self-hosted production laptop:

```bash
cd ~/Sterling
git fetch --no-tags origin main
bash -c "$(git show origin/main:scripts/deploy.sh)" -- --install
```

One-time enrollment installs a user systemd timer that follows committed main revisions. After enrollment, the developer pushes to main; the host fetches and deploys. Manual deployment is `bash scripts/deploy.sh`. Inspect the timer/service with `systemctl --user status sterling-routine-deploy.timer` and `journalctl --user -u sterling-routine-deploy.service -n 40`. A successful push is not proof of public deployment.

## Routine policy

**Private-development release timing — owner-directed, 2026-12-03.** No market-hours or time-of-day freeze applies to development merges, publication, routine deployments, necessary service restarts or release-identity verification while Sterling is in private development with live entry disabled. This supersedes earlier timed release restrictions. It does not waive fresh broker flatness, no active automation, durable HALT, SAFE MODE, kill switch, authentication, tenant isolation, storage/recovery safeguards, or actual build and publication verification. Do not activate live trading. Re-establish an explicit owner-approved operational release-window policy before live-trading authorization or customer launch.

> **Mandatory feature-branch lifecycle — owner-directed, 2026-12-03.** `main` and `dev` are the only permanent development branches. After a feature/fix/ops branch has been merged into canonical history, `dev` is synchronized, and its changes are verified deployed to production, delete the merged branch from origin and any safely removable local copy. This is part of completing every deployment, not a separate approval or backup job. Never delete `main`, `dev`, tags, explicitly retained recovery/archive refs, a checked-out branch, or a branch with commits not reachable from the deployed revision and both canonical branches. Do not delete on merge alone or on a failed/unverified deployment. Use the routine post-publication cleanup in `scripts/cleanup_merged_branches.py`; report deletion failures separately without rebuilding or restarting services. Squash/rebase or otherwise ambiguous history requires proof of equivalent integration before deletion; do not force-delete unique work.


- No required PR, independent code review, CI/CD job, automated test suite, repeated certification, backup capture, restore drill or proof receipt solely to deliver a routine change.
- Do not delete or overwrite existing backups, broker configuration, untracked data, tests or historical evidence. Schedule backups independently. This policy does not claim a recovery point exists for each new build.
- Existing immutable frontend publisher performs the necessary compilation and verifies actual release identity. It does not restart an unchanged trading backend. Already published builds are not rebuilt by the timer.
- If backend runtime or frontend/backend contracts change, restart only after fresh broker inventory is known flat, no automation is present, global HALT is durable and SAFE MODE is active. No recovery snapshot is created by the routine script. An unavailable broker observation is not a flat book.
- Explicit schema migration, backend dependency installation and systemd unit changes remain separate technical operations. Data-dependent or destructive changes require an explicit recovery plan. A failed restart leaves live entry subject to its existing fail-closed runtime controls; no automatic destructive rollback is attempted.
- The existing publisher retains only its normal temporary configuration rollback and build artifacts; these are not full backup archives.
- Live-trading approval, security, authorization and customer-launch certification are independent. The routine command cannot activate live entries or clear SAFE MODE.
- Tests and reviews can be requested explicitly, and the full recovery workflow remains available. Never report unexecuted checks as passed.

## Verification status

Repository implementation alone does not enroll or validate the actual host. Run the installation command on the host and observe its output; public verification is required before saying a release is deployed.
