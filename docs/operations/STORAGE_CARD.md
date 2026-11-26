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
