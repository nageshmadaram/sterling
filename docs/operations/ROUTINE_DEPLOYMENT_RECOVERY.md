> **Project-wide routine deployment — owner-directed, 2026-12-03 (current).** Use `bash scripts/deploy.sh` for private-development releases. Once the host is enrolled with `bash scripts/deploy.sh --install`, pushes to canonical `main` are followed automatically. No mandatory PR, independent review, CI/CD checks, test suites, full backup, restore drill, recovery receipt or release certification is part of the routine path. Keep existing tests and backups; schedule recovery independently. Report checks as NOT RUN rather than fabricating passes. Build and actual publication verification are necessary to deliver runnable code. Compatible UI updates do not restart the backend; routine backend restarts require fresh broker flatness, no active automation, durable HALT and SAFE MODE. Dependency installation, explicit schema migration and service-unit changes retain their technical procedures. Never waive live-entry authorization, order protection, tenant isolation, or authentication. See [routine deploy policy](SIMPLE_DEPLOYMENT.md). This rule supersedes conflicting earlier routine-deployment instructions, not live-trading or customer-launch rules.

# Project-wide routine deployment recovery policy

Owner-directed 2026-12-03. Scope: every Sterling private-development workspace,
strategy, API, presentation, deployment runner and operator workflow. Sterling V2
is excluded. No live-entry authorization is granted.

## Default: deployment is not recovery

- Do not invoke backup creation, Restic capture, full snapshot materialization,
  isolated database restore, or independent recovery mirroring as an automatic
  side effect of a routine deployment.
- Compatible UI-only publication preserves the broker backend PID and needs
  no deployment-triggered recovery operation.
- A coordinated low-risk maintenance release can reuse an already established
  full recovery proof only under an explicit reviewed source-scope profile.
  Match the full running release SHA, immutable snapshot ID, configured private
  repository, prior proof and current recovery coverage. Enforce the existing
  maximum age (24 hours), check current snapshot presence and authenticate its
  release/coverage metadata. This is historical proof reuse, NOT a fresh full
  integrity scrub or new release certification.
- Repeat live broker reconciliation, verify zero managed positions/intents,
  known flat broker inventory with no working automation, SAFE MODE and the
  initialized durable global HALT immediately before any restart. Check exact
  source and running backend identity and clean working tree. Never use a
  previous maintenance authorization or broker answer in place of a new one.
- No implicit fallbacks. Missing, stale, conflicting, inaccessible or
  incomplete evidence blocks with the exact reason. Do not start a new
  recovery cycle to clear that blocker automatically.
- New schemas, migrations, destructive writes, unresolved current storage
  failures, changed execution or risk controls, recovery implementation changes,
  unreviewed source scopes, and release/live-entry certification remain on
  their stricter recovery path. No operator flag grants arbitrary scope reuse.
- Maintain separate scheduled or explicitly requested recovery and independent
  mirroring workflows. Preserve existing backups and historical records.
  A newly installed release may have PENDING_SEPARATE_RECOVERY_WORKFLOW;
  a rollback snapshot of the old SHA is not a new-release recovery proof.
  Do not assert complete recovery or go-live acceptance for it.

## Implementation and verification

The reviewed APEX history profile is implemented in
`scripts/maintenance_reuse.py` with exact base and target SHAs and an exact
changed-path set. It requires a previously completed full restore verdict and
a current private receipt; a failed prior broker check is never treated as an
approved restart. It queries only bounded authenticated recovery metadata,
checks current artifact coverage and uses the existing maintenance blockers
with the explicitly identified historical proof and fresh broker observation.
The reused verdict is a separate evidence class and cannot recursively become
a full-restore proof. There is no backup/restore fallback.

The pinned APEX operator runner resumes from existing recovery and deployment
checkpoints, retains previous logs, refuses unknown release transitions, and
does not create a pre- or post-release capture. Its maintenance-only identity
freeze records genuine release facts without invoking the full advisory
certification report's expensive recovery check. The normal certification
and live-entry authority code remains unchanged.

The policy applies to every future release. New coordinated low-risk profiles
must be reviewed and implemented before they can reuse proof; unsupported
legacy runners must not be used to circumvent the rule. Existing backup,
restore, recovery and go-live certification commands remain available for
their intended separate purposes. This initial implementation is not a claim
that every legacy caller has been migrated. Inventory and retire redundant
deployment-time calls before enabling additional profiles.

Validation: the policy includes dependency-free contract self-tests
(`python scripts/maintenance_reuse.py --self-test`), including stale/mismatched
receipt and scope refusal, prior proof and missing proof. Run them before
host operation. Host evidence, real repository metadata checks, actual
restart, public build verification and independent recovery remain distinct
acceptance results. No tests or deployment are claimed passed by this document.

## Integrated operator commands

- `scripts/sterlingctl freeze` (or `freeze --maintenance`): routine halted
  identity-only freeze. Exact running backend identity, clean source/tag,
  fresh known-flat broker inventory, initialized HALT and SAFE MODE are
  mandatory. No certification report, capture or full restore. It does not
  authorize a restart or live entries.
- `scripts/sterlingctl freeze --full-certification`: explicitly selected
  original full certification diagnostics; the go-live runbook continues to
  require actual target recovery and certification.
- `scripts/recover_frozen_identity_and_deploy.sh` is retired: the one-off
  November script is retained in immutable Git history, but the current
  entrypoint refuses before touching the host. It cannot accidentally start
  its legacy multi-backup workflow.
- `scripts/sterling_release.py` and compatible presentation publishers share
  nonblocking release locks, exact identity checks, and bounded progress
  reporting. They do not restart the broker backend or trigger recovery.
- Integrated offline acceptance: `scripts/verify_release_ops_candidate.sh
  FULL_SHA`. This includes mocked routine/full freeze dispatch and safety
  refusals, the retired entrypoint, prior-proof self-tests, and the earlier
  presentation-operation regressions. It uses an isolated source archive,
  never production credentials, databases, services, or backup operations.

This is source-level consolidation. Existing deployed operators use their
currently installed versions until deliberately updated. No claim of universal
legacy caller migration or successful host validation is made before evidence.
