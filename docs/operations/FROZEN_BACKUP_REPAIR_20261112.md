# Controlled repair of stale frozen identity before integrated MFA deployment

## Observed production-state blocker

On 2026-11-12 the active Ubuntu backend was reported as `56e9300fa23a6b33861dcb99431a8c5e3cf7f077` with 5.2 GiB free on `/`. `sterlingctl backup` created a new immutable snapshot, but `restore-check` failed because the included `state/release_manifest.json` carried a different `build.runtime_sha` and `build.release_tag` from the backup's live build identity. The failed backup and its failing manifest are historical evidence; never edit, regenerate, or re-label them.

The public presentation was independently observed on `ca2098cd95601a402bebb12292644f029884dd80`; reviewed main `cda0ee8da2b768a7874e4a0a8f7caa7d27146c72` has exactly identical `frontend/src`, `sterling-iptv`, `sterling-radio`, and backend media-template contents. The only newer backend application change is MFA recovery-code handling, in addition to test files. A previously suggested deployment against the older `543519dca...` candidate must not be reused blindly.

## Reviewed operator workflow

Run `scripts/recover_frozen_identity_and_deploy.sh` as an operator action on the real Ubuntu host, after reading its source. This is **not** a GitHub Actions/CI deploy and MUST NOT be run in an unrelated box. The helper is fail-closed: it requires exact current main SHA, the expected running backend and clean tracked source, verifies an untracked pinned presentation manager against its immutable Git object before narrowly excluding that local generated script, and ensures frontend/TV/Radio blobs have not changed since the running approved presentation.

Before archiving any active release records, it checks existing SAFE_MODE plus initialized durable global HALT. It copies/checksums and moves the stale frozen release and strategy files into a private maintenance evidence directory, creating a new annotated rollback tag for the exact running source. It runs Sterling's canonical `freeze`, `verify`, `backup`, `restore-check`, and fresh-broker `maintenance-check`. An unsuccessful freeze restores the historical frozen pair and archives partial outputs. Original failed backup data remains unchanged.

The maintenance check must separately verify fresh broker inventory, zero Sterling-managed positions/unresolved intents, no exposure-capable external automation, safe mode, HALT, correct backend-SHA backup and successful isolated restore. It does not enable broker entries. Only after it passes does the helper fast-forward the checkout to the reviewed SHA and restart **only** the already-installed backend service. It verifies the new health SHA, re-freezes the newly running release under a distinct tag, takes a fresh post-freeze backup, proves its restore and only then invokes the existing `deploy_presentation.sh` publisher. Local/public/backend exact SHAs are checked independently. On any failure, report `BLOCKED`; do not claim success or alter risk controls.

The helper intentionally does **not** rotate secrets, modify trading settings, delete historical backup artifacts, flatten broker positions, create new brokerage credentials, or bypass any protective check. The full artifact does not itself verify key escrow, a signed iOS/Android build, Telegram in-device acceptance, or hosted CI compliance.

## Disk reserve

The previous failed full backup is used solely as a *size estimate*, never as restore evidence. Before changing any frozen records, the script requires enough free capacity for two new backups, one isolated restore, and a 2 GiB reserve. With limited root headroom, it will refuse. If a separate trusted and already mounted ext4/XFS/Btrfs disk is available, operators may select its **existing directory** via `STERLING_MAINTENANCE_BACKUP_ROOT=/absolute/mounted/path` when executing. The helper verifies it is a different filesystem and uses that backup disk for isolated restore scratch. Do not silently direct backups onto a missing mountpoint or a world-readable removable filesystem.

This is a controlled operator procedure, not an independently approved trading go-live. Keep live entries unauthorized after source publication.
