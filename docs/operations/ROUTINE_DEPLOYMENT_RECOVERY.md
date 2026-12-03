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
