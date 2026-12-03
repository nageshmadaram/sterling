# Sterling release workflow v2 — simple where safe, strict where necessary

## User journey

1. Open **GitHub / Pull Request Report** (also KITE → System → Pull requests).
2. Choose main, an open PR or a recently merged PR from **one shared dropdown**.
   The existing diagram displays Source → PR → CI → Main → Build → Compatibility → Site.
3. Use **Release without the guesswork** to configure a deployment source.
   Selected PR and deployment ref are distinct: an open PR is never directly
   published to production, and a merged PR alone does not prove deployment.
4. Choose **Inspect plan** (no service changes; fetches the selected Git ref) or **Publish on Ubuntu**.
   The UI generates a command, which the authorized operator runs locally.
5. Verify the exact CLI result, service identities and local/Cloudflare builds.

## Operator commands

    python3 scripts/sterling_release.py status
    python3 scripts/sterling_release.py plan --ref origin/main
    python3 scripts/sterling_release.py deploy --ref origin/main --yes

For compatible presentation branches:

    python3 scripts/sterling_release.py plan \
      --ref refs/remotes/origin/release/approved-frontend-only
    python3 scripts/sterling_release.py deploy \
      --ref refs/remotes/origin/release/approved-frontend-only \
      --sha YOUR_EXACT_40_CHARACTER_SHA --yes

The planner in the PR Report produces a source-pinned bootstrap command for
older installations without a local copy of the CLI. The CLI uses the running
backend's immutable SHA, not the local checkout HEAD.

## Editable options

| Setting | Default | Alternative | Behavior |
| --- | --- | --- | --- |
| Source | origin/main | refs/remotes/origin/release/* | Only main or explicit release branch; no unmerged PR |
| CI | advisory | required | Advisory records uncertainty. Required checks authenticated GitHub check-runs via gh CLI; unknown blocks |
| Public verification | best-effort | required | Best effort retains verified local UI when public signed probe fails. Required mode returns incomplete but does not undo verified local UI |
| Updates | pinned | auto | Auto-follow allowed only for main; never bypasses backend compatibility |
| Notification | on | off | Presentation supervisor notification attempts only; no claim of actual delivery |
| Action | plan | deploy --yes | Plan fetches the selected Git ref but has no publication effects. Deploy requires operator action |

The user can modify operational preferences, not GitHub branch protection or
live-trading approvals. Advisory CI never means tests passed. Production backend
rollouts still require their own approval, recovery and risk procedure.

## Routine recovery policy

The project-wide [routine recovery policy](../operations/ROUTINE_DEPLOYMENT_RECOVERY.md) forbids automatic backup, full restore or certification solely for compatible presentation publication. Preserve backend PID and existing safety controls. Coordinated backend updates need an explicit reviewed maintenance scope; a routine identity freeze is not restart authorization. The full recovery and go-live commands remain separate.

## Unconditional invariants

- Verified host services and backend process identity.
- Running backend source/configuration and dependencies unchanged; backend/app
  updates require a separately coordinated release.
- Gateway and critical frontend/backend transport contracts unchanged.
- Immutable Git source, exact SHA when provided, no release rewind.
- Isolated TypeScript/Vite build, metadata verification, disk reserve, local
  signed release identity and backend PID preservation.
- No broker restart, order mutation, SAFE_MODE/SHADOW/HALT change, credential
  exposure, role bypass or branch-protection bypass.

## Failure cases fixed by the design

1. Main advances to newer broker code: publication reports incompatible source,
   and the operator can select a known compatible frontend-only release branch.
2. The public Cloudflare probe fails while the newly published frontend works
   locally: result becomes *local deployed / public unverified*, not a silent
   rollback of a working UI.
3. CI jobs fail to start because of billing/runners: the advisory CI mode
   continues to display the actual failed/unknown evidence, without claiming
   app tests passed. Immutable build validation remains mandatory.
4. Historic scripts scattered their behavior across manual fetch, staging,
   publisher environment edits and service restarts: the new CLI consolidates
   the flow behind plan/deploy/status with explicit, auditable options.
5. Sterling's named Cloudflare hostname and verified quick-tunnel hostnames
   are accepted in release/status link validation; arbitrary external hosts,
   paths, ports and query parameters remain denied.

## Verification matrix

| Condition | Expected behavior |
| --- | --- |
| New backend runtime source | BLOCKED; do not restart the broker |
| Compatible build, local/public versions match | deployed; exact SHA |
| Compatible build, local verified, public signature unavailable | partial; preserve UI and pinned publisher |
| CI required, evidence unknown or failed | BLOCKED: CI_REQUIRED |
| CI advisory, GitHub startup failure | Advisory; never report a test pass |
| Ref moved after expected SHA | BLOCKED: expected SHA mismatch |
| Target is not descendant of current published UI | BLOCKED: DIVERGENT_RELEASE |
| Running backend PID changed | BLOCKED; inspect broker recovery |

## Validation and scope

- Build: cd frontend && npm ci && npm run build
- Unit: cd frontend && npx vitest run src/components/kite/__tests__/deploymentPlanner.test.ts src/components/kite/__tests__/PullRequestReportPane.test.tsx
- Python: python3 -m py_compile scripts/sterling_release.py
- Browser: verify 390px, 768px, desktop, keyboard accessibility, PR dropdown,
  main/open/merged states and generated policy command after changing options.
- Host: plan first, then authorized deploy. Capture before/after backend PID,
  local/cloudflare SHAs, and partial/public failure evidence.

This PR changes source only. No running Ubuntu process, broker, GitHub
merge, deployment or production approval was executed in this change session.


## Recovery after a failed public verification

Do not repeat a successful build or restart merely because an HTTP client was
denied by Cloudflare. Use the installed release's exact SHA:

    python3 scripts/sterling_release.py verify --ref origin/main --sha FULL_SHA

This verifies the current immutable pointer, local gateway, running backend
identity and public route. It never activates a service. Exit 3 means the
local release was verified but public verification remains incomplete; exit 2
means a required check failed. Re-run verification only after the reported
condition is resolved. A contradictory public SHA is a failure, not a cached
success. Signed canonical launcher headers are restricted to release probes;
this does not weaken gateway authentication or authorize broker execution.

Presentation deployment records the observed phase in
`.runtime/stack/release-checkpoints/<SHA>.json`. These are atomic diagnostic
receipts, not permission to skip fresh identity or maintenance checks. The
web deployment CLI and the legacy presentation entrypoints share
`.runtime/stack/release-v2.lock`, refusing concurrent attempts rather than
waiting. Do not delete a lock file to defeat an active flock.

The reviewed web activation uses a single stable managed systemd override
slot, preserves known startup flags, and checks effective loaded ExecStart
before restarting the web service. Unknown higher-priority or operator-owned
overrides block activation. Older storage/network drop-ins are intentionally
preserved; host-wide consolidation requires a separate inventory and rehearsal.

Offline validation of an exact operations candidate:

    bash scripts/verify_release_ops_candidate.sh FULL_SHA

The validator archives only committed operator source and targeted tests into
private temporary storage, checks shell/Python syntax, runs offline tests and
verifies the generated-manager ignore rule. It never starts services or reads
production credentials. Full coordinated backend deployment, recovery mirror
independence and real host activation remain separate acceptance scopes.

Heartbeat messages mean a process is still emitting diagnostics, not that
storage is advancing. A Linux uninterruptible I/O wait cannot be made reliably
terminable by a userspace timeout. Do not clear safety state or retry a capture
while another operation may still own it.
