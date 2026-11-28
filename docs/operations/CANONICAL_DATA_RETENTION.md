# Canonical data retention and deduplicated recovery

The owner requires one authoritative live dataset per logical domain and no avoidable duplicate backup content. Retain every unique historical market observation, expired-options record, research result, strategy parameter/model, paper and live execution record, permission, configuration and safety/recovery record. Conflicting historical records are not duplicates. Do not delete or reset live state. Keep verified rollback points and independent physical recovery protection.

## Implemented interfaces (candidate; validate before production)

Use an initialized local Restic format-v2 repository, a private password file (outside all backup trees), and a private dm-crypt-mounted scratch directory separate from source and repository. These are operator provisioned. The adapter checks the scratch mount's block-device type. Do not initialize a repository on an unverified mount. Protect the password separately. Prefer a physically independent recovery disk; encryption and separate loop images do not prove independence.

- `scripts/sterlingctl recovery-import BACKUP REPO SCRATCH PASSWORD_FILE` imports an immutable checksummed Sterling backup, verifies the original with existing restore proof, restores the exact new snapshot, compares all file content and proves the restored snapshot. The source is always retained.
- `scripts/sterlingctl recovery-capture REPO SCRATCH PASSWORD_FILE` uses canonical online SQLite backup and coverage checks, then performs the same import and proof. A successful capture removes only its own temporary full snapshot. Failed capture staging remains; later captures refuse to create more until it is resolved.
- `scripts/sterlingctl recovery-restore SNAPSHOT REPO SCRATCH PASSWORD_FILE` materializes a full snapshot ID into a new isolated directory and proves restoration. Never restore an older database over active live state.
- `scripts/sterlingctl recovery-maintenance-check SNAPSHOT REPO SCRATCH PASSWORD_FILE` runs the existing halted maintenance gate against an isolated exact snapshot and another empty restore target. No restart or entry authorization is granted by the recovery adapter.

All commands require explicit paths and fail on nonzero Restic status. No automatic prune, forget, legacy deletion, database row merge or trading-control changes. Restic deduplicates chunks across snapshots within a repository; it does not make independent disaster recovery copies unnecessary. A temporary full SQLite snapshot is still required for consistency. Budget scratch for up to three simultaneous materializations, plus other existing scratch and repository growth; measure real allocated bytes rather than logical size.

## Scheduled operation and deployment

After a real capture and isolated restore pass, set the following in the running backend and operator CLI's existing configuration source (never commit password contents):

    STERLING_RECOVERY_REQUIRED=1
    STERLING_RECOVERY_REPOSITORY=/verified/mount/restic
    STERLING_RECOVERY_SCRATCH=/verified/encrypted/mount/scratch
    STERLING_RECOVERY_PASSWORD_FILE=/private/path/recovery-password

When configured, the post-market scheduler captures once, generates its daily report from the verified snapshot, and only marks the package complete after both succeed. Incomplete configuration or capture failure never falls back to a legacy date-directory copy. Legacy standalone Snapback backup and `sterlingctl backup` also route to the recovery store. `sterlingctl restore-check` checks the latest recorded recovery snapshot in isolation. The CLI emits `recovery SNAPSHOT_ID` rather than a fictitious `backup DIRECTORY`; old deployment scripts that parse a full directory must be migrated, not forced past their checks.

Use a single scheduler: disable the obsolete host full-backup timer after the new flow is verified; do not run parallel daily full-copy jobs. The legacy date-only pruning API is now non-destructive. With no recovery configuration and no REQUIRED flag, legacy backup creation still works for existing installations pending their migration. Do not treat that compatibility mode as policy acceptance.

The doctor reports recovery age and historical proof honestly (not a fresh restore). Release certification materializes the exact recorded snapshot and runs the original exact-SHA, age, checksum, fresh restore and frozen-contract checks. The maintenance gate remains unchanged. For release updates, use a compatible verified recovery point before restart and create a deduplicated post-freeze recovery point for the new release, never a synthetic PASS.

## Migration audit

Run against explicitly selected offline legacy directories, not arbitrary live directories:

    cd backend
    python -m app.core.recovery_migration --repository REPO --scratch SCRATCH --password-file PASSWORD_FILE OLD_DIR [OTHER_DIR ...]
    python -m app.core.recovery_migration --repository REPO --scratch SCRATCH --password-file PASSWORD_FILE --apply OLD_DIR [OTHER_DIR ...]

The first command inventories and reports exact directory-content matches and allocated bytes. The second imports each recoverable snapshot, proves restoration, measures repository growth and reports unresolved inputs. Neither deletes any original. A failed or incomplete old snapshot can contain unique history; do not rewrite its manifest or discard it. Existing GPG archives must be decrypted into isolated encrypted scratch with the original password, then audited; encrypted archives cannot meaningfully deduplicate across their opaque ciphertext. Preserve failed proofs separately.

For database record comparison, supply an explicit domain-reviewed JSON table-to-key-columns mapping:

    python -m app.core.retention_audit OLD_OFFLINE_DB NEW_OFFLINE_DB IDENTITY_JSON

The audit compares complete row values under supplied identity keys, reports exact matches, historical-only and conflicting records, refuses ambiguous or changed schemas, and never authorizes deletion. Do not infer business identity from table names or a generic primary key. Do not run against a changing live DB or a snapshot with WAL/journal sidecars. Domain key registry and conflict reconciliation require actual production schema inspection.

## Acceptance and remaining operator gates

- Run focused tests with Restic installed and disposable encrypted storage, including crash, low-space, missing-password, incorrect-manifest, same-path and corrupt-object cases.
- Confirm the service uses the same configured source paths as the CLI and that the daily report is correct. Confirm no old timer, cron job or external backup creator still produces full copies.
- Audit all legacy installations, encrypted archives, runtime/research/model/options data, unpublished work and configuration; current declared backup coverage does not establish every historical dataset is captured. Deployment configuration is referenced by checksum, not copied by the standard backup manifest. Retain it separately in secure recovery storage.
- Verify restoration independently, verify independent physical copies, report actual allocated bytes before/after and measure redundancy. Only then approve specific redundant-copy deletion. Keep unique historical recovery references; do not age-prune them.
- Consolidate SD storage only after independent copy and integrity verification. Two encrypted images on the same SD card are one physical failure domain.
- No live deployment, source deletion, row merge, or trading activation implied by this implementation candidate.
