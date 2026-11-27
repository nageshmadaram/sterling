# Canonical retention and deduplicated recovery

The owner requires one authoritative live dataset per logical domain and no avoidable duplicate backup content. Retain every unique historical market observation, expired-options record, research result, strategy parameter/model, paper and live execution record, permission, configuration and safety/recovery record. Conflicting historical records are not duplicates. Do not delete or reset live state. Keep verified rollback points and independent physical recovery protection.

## Phase 1: explicit Restic recovery path

Use an initialized local Restic format-v2 repository, a private password file (outside all backup trees), and a private encrypted scratch directory separate from source and repository. These are operator provisioned. Do not initialize a repository on an unverified mount. Protect the password separately. Repository encryption is provided by Restic; scratch encryption is an operator prerequisite, not verified by the adapter. Prefer a physically independent recovery disk.

- `scripts/sterlingctl recovery-import BACKUP REPO SCRATCH PASSWORD_FILE` imports an immutable checksummed Sterling backup, verifies the original with existing restore proof, restores the exact new snapshot, compares all file content and proves the restored snapshot. The source is always retained.
- `scripts/sterlingctl recovery-capture REPO SCRATCH PASSWORD_FILE` uses the canonical online SQLite backup mechanism and coverage checks, then performs the same import and proof. A successful capture removes only its own temporary full snapshot. Failed capture staging remains available for investigation.
- `scripts/sterlingctl recovery-restore SNAPSHOT REPO SCRATCH PASSWORD_FILE` materializes a full snapshot ID into a new isolated directory and proves restoration. Pass its reported backup directory to the unchanged maintenance gate with another empty restore destination. Never restore an older database over active live state.

All commands require explicit paths and fail on nonzero Restic status. No automatic prune, forget, legacy deletion, database row merge or trading-control changes. Restic deduplicates chunks across snapshots within a repository; it does not make independent disaster recovery copies unnecessary. A temporary full SQLite snapshot is still required for consistency. Budget scratch for up to three simultaneous materializations; measure real allocated bytes rather than logical size.

## Pending before activating policy in production

- Run focused tests with Restic installed and disposable encrypted storage, including crash, low-space, missing-password, incorrect-manifest, same-path and corrupt-object cases.
- Integrate the post-market Snapback scheduler (which currently writes and augments a date-directory backup before generating its report) and host systemd daily backup job with one coordinated, locked recovery workflow. Do not mark a session complete without a verified report and snapshot. Prevent repeated failure retries from filling scratch. Audit other backup creators/installers.
- Teach backup age, certification, daily digest and health diagnostics to consume verified repository evidence without misrepresenting coverage. Keep legacy maintenance and rollback checks.
- Inventory all legacy snapshots, encrypted archives, runtime data, unpublished work and configuration. Some historical files may fail today's proof or contain unique data. Preserve them, classify separately and do not automatically delete. Do not assume latest snapshot contains older deleted records.
- Define domain-specific record identity, exact versus revised data, referential integrity and conflict quarantine; no global SQL DISTINCT or automatic historical deletion.
- Verify restoration independently, verify independent physical copies, report repository physical bytes before/after and measure actual redundancy. Only then approve exact legacy redundant-copy deletion. Keep unique historical recovery references; do not age-prune them.
- Consolidate SD storage only after independent copy and integrity verification. Two encrypted images on the same SD card are one physical failure domain.
- No live deployment or trading activation implied by this implementation candidate.

The prior daily full-snapshot workflow remains unchanged until these integrations and host checks are complete. Do not treat phase 1 as fulfillment of zero redundancy across the installation.
