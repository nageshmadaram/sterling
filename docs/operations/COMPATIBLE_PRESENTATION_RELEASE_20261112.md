# Sterling presentation release compatible with existing backend

## Scope and immutable source

Branch `release/compatible-presentation-backend56-20261112` is based on GitHub main `543519dca341ff8b5aaef1b4cdaacc3d940576c7`, but retains the exact running backend source from `56e9300fa23a6b33861dcb99431a8c5e3cf7f077`. The main-branch backend change to `backend/app/services/auth/mfa.py` (case-insensitive hexadecimal recovery-code acceptance) and its two corresponding offline backend test changes are **deliberately excluded** from this web-only release. The actual backend is not restarted or edited; the recovery-code backend enhancement requires its own governed backend release.

The release includes the current frontend, TV/radio HTML templates and static assets, reviewed frontend publisher, web gateway runtime proof, and native mobile app source from the current repository. The native mobile app is **not** packaged, signed or deployed by this web release. Offline QA documents and tests are not evidence of a device acceptance run.

## Failure being addressed

The previous `scripts/deploy_presentation.sh` fast-forwarded to `origin/main` but was required to fail closed when the running backend at `56e9300...` differed from main's authentication source. The previous web manager also repeatedly cached a negative MFA gateway proof at startup, addressed by PR #625. This release uses an isolated pinned branch without merging or resetting `main`, and retains live source/gateway and broker runtime checks. It does not add an exemption for MFA Python runtime changes.

## Deployment workflow

1. Check independent systemd service identity and live backend startup SHA, and preserve the last published frontend.
2. Fetch exact immutable branch ref and require its commit SHA to match the explicit operator-reviewed target.
3. Require backend ancestry, exact core frontend transport/build contract identity, and reject any backend source delta other than two reviewed media templates and the exact offline Telegram/login test file.
4. Verify current on-disk Node gateway source equals the reviewed immutable Git blob. Install the reviewed immutable web manager under `scripts/.sterling-web-<SHA>.py`.
5. Stage the Git-archived frontend in an isolated scratch tree. Verify index and two SHA metadata files; the stager **never changes the published pointer**.
6. If necessary, atomically update only the two backend-served media HTML documents. Never overwrite unreviewed local edits; back up previous template files.
7. Import the exact target manager bytes. Require unchanged live backend SHA, `/health` live execution false, preserved broker PID, owned FastAPI gateway, matching media template blob bytes, complete backend-source identity and live MFA gateway challenge proof. No offline override is accepted.
8. Make a private backup of the existing `.env` and prior web drop-in. Update only `STERLING_PUBLISH_REF` and `STERLING_PUBLISH_FETCH=0`; set a higher-priority **web service** override to the SHA-pinned manager. Never edit `sterling-backend.service`.
9. Restart **only** `sterling-web.service`. Verify unchanged backend PID and exact local/public `__sterling_web_health.release_commit` identity. Failure leaves the previous published frontend in place when the publisher rejects the target, and records backup location for operator recovery.

Run on the *physical* Sterling Ubuntu host, not from the separate Box clone:

```bash
cd "$HOME/Sterling"
git fetch --no-tags origin 'refs/heads/release/compatible-presentation-backend56-20261112:refs/remotes/origin/release/compatible-presentation-backend56-20261112'
TARGET="$(git rev-parse refs/remotes/origin/release/compatible-presentation-backend56-20261112)"
# Compare TARGET to the final immutable reviewed commit before executing.
STERLING_RELEASE_TARGET_SHA="$TARGET" bash -c "$(git show "$TARGET:scripts/deploy_pinned_presentation.sh")"
```

Never run a new frontend publisher while the presentation manager holds its exclusive lock. This command stages immutable assets independently, changes only the web service's reviewed ref, and lets that service publish. If the running backend has changed again, the source proof fails closed; a new release review is required.

## Evidence and limitations

The release publisher, isolated stager and MFA evidence regression suites pass in the cloud review worktree. Full device/browser, live broker exposure, actual production backup/restore, user MFA enrollment and the physical site's new public revision still require independent evidence. Do not call the release deployed until the public health endpoint returns the pinned SHA. Existing SAFE_MODE and live trading restrictions remain unchanged.
