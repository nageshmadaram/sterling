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
