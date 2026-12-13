# Sterling card operation

The 26 November host migration keeps the original machine installation in place
as a backup and runs the same installed release from the encrypted Linux volume
on the 256 GB card. The Arc draft source is not thereby deployed.

Active application: `/run/media/nageshmadaram/STERLING-CARD/Sterling`.

The familiar startup command is supported from the active card folder:

```sh
cd /run/media/nageshmadaram/STERLING-CARD/Sterling
./sterling.sh up
```

It starts the configured backend/web user services instead of creating a second
manager. Already-running services are retained. A different checkout, incomplete
managed setup or service-start failure refuses without falling back to another
manager. Plain `up` uses the reviewed service settings; extra launcher flags are
refused on managed hosts. Standalone installations without those services retain
the original Python launcher. `./sterling.sh status` remains available.
Python/base runtime: the volume's `Runtime/` directory. Future rollback backups:
the volume's `Backups/` directory. Original backup: `/home/nageshmadaram/Sterling`.
Existing unrelated card files remain untouched. The Linux volume occupies a
40 GiB encrypted file within the existing exFAT filesystem; this is not a
reformatted card or an assertion that the entire card was empty.

The protected machine-side `~/.config/sterling/storage-card.json` identifies the
outer card, image, encryption and filesystem UUIDs and exact mountpoint. The
owner-only `storage-card.key` unlocks only that preprovisioned image. Do not put
the key in source control, logs, command arguments or the plaintext card. The
helper cannot format a disk and refuses missing/wrong storage, changed identity,
read-only storage or less than 2 GiB free. It never starts an empty replacement
database or automatically uses the original backup.

The small bootstrap is installed at
`~/.local/libexec/sterling_storage_card.py`, using the machine's system Python
and UDisks/Gio. `deploy/systemd/sterling-storage-card.service` mounts/unlocks and
verifies before service working directories are resolved. Each application
service also has the final verification drop-in shown in
`deploy/systemd/sterling-card-storage.conf`. An ExecStartPre mount alone is
insufficient when the service WorkingDirectory is on an absent card. Preserve
the existing trusted launcher, release pin, environment and security controls;
change only the active storage paths. Existing legacy DB layout must remain
explicit: do not invent STERLING_STATE_ROOT and accidentally select new DBs.

Backend, web, session probe and keep-awake all operate from the card. Keep the
card connected while they run. Before removal, stop all four normally and
verify that no application writer remains. Boot before a user login may lack
UDisks mount authorization; startup then refuses. Actual machine reboot and
physical card removal under load were not tested. A wrong-volume systemd start
was tested independently and never ran its application command.

Rollback is a deliberate operation, requiring a fresh exposure/maintenance
check and a decision about data written since migration. Original service and
terminal configuration is retained privately in
`~/.config/sterling/storage-migration-20261126/`. Never start the original backup
alongside the active card installation, blindly overwrite new card state, or
release SAFE_MODE/HALTED as part of storage recovery.

Verification receipts and actual test results:
`docs/qa/2026-11-26/arc-card-cutover/`. The original local TV template change was
copied and preserved. Both stopped-source database copies matched by checksum
and integrity; 5,428 tracked files matched before operational path rebasing.

## SD-only application workspace (12 December)

Owner requirement: Sterling workloads on the operator Ubuntu host must not use
its root filesystem for application state, captures, research configuration,
worktrees, dependencies, build artifacts, backups, caches or temporary files.
Do not fall back to the retained installation or an unmounted card directory.
Small OS bootstrap/service definitions and the existing protected unlock key
remain host metadata; system journal and OS behavior are separate concerns.

The Unified verifier and managed daily launcher source
`scripts/sterling_sd_workspace.sh`, which reuses the installed storage identity
verifier and its 2 GiB reserve, validates canonical paths and mount targets,
and exports temporary/cache paths under `SterlingWork` on the encrypted card.
The managed research service requires the storage unit and verifies again
before its wrapper starts. Private research configuration and environment files
belong under `SterlingWork/config/`; the environment must explicitly specify
`STERLING_UNIFIED_SOURCE_ROOT` and `STERLING_UNIFIED_PYTHON` on the card.
The wrapper validates configured paths before running the existing daily
launcher; its authorization and pinned-source checks remain intact.

Hosted GitHub Actions verification uses the hosted runner's temporary area;
this is not an exception for the operator machine. No timer enablement,
market capture, live execution or production restart is part of this change.
This scoped change is not OS-level write confinement: other manual entrypoints,
existing services, package/build subprocesses, and mount-loss behavior still
require host audit and verification. Do not claim project-wide enforcement.

## Managed runtime/build cache enforcement (14 December preparation)

Routine deployment on the configured card installs an owner-only environment
file in `SterlingWork/config/card-runtime-cache.env` and small systemd
drop-ins for the backend and web. These route TMPDIR/TMP/TEMP, npm, pip,
uv and XDG cache paths to the verified encrypted volume without changing HOME,
the application state root or broker database path. The immutable UI staging
tool and web supervisor independently verify the managed workspace before
build/bootstrap writes. Standalone non-managed installations are unchanged.

The auxiliary InstaBox bridge no longer silently defaults to root-backed
XDG state on a managed card host. Existing legacy receipts/disable markers
are preserved and require an explicit state migration before remote jobs
can resume. Research wrappers use card-backed XDG state as well.

This is targeted managed-path enforcement, not a sandbox for every OS process
or manually executed recovery command. Previously retained recovery/backup
directories in the home filesystem are **not** deleted or moved by deploy.
Their contents and redundancy must be checked separately before reclaiming
space. OS journals, system packages and small service/bootstrap metadata
remain host concerns. Actual running service environment and available
space must be verified on the operator machine after deployment.
