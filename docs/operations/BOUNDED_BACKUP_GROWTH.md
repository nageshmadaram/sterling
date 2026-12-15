# Bounded backups and capture storage reservation

The observed card drop from about5.8GiB to4.8GiB was dominated by a background Snapback full-backup attempt. The21:41 attempt's main-database partial reached1,111,490,560bytes, alongside an earlier996,147,200byte partial from20:40. The live database's logical growth was much smaller. Existing partials, verified snapshots, raw captures and reports were preserved.

The online-copy helper previously had no explicit source read transaction or duration bound. Concurrent WAL commits can restart SQLite backup progress repeatedly. A regression reproduces this behavior by committing a write during the first backup progress callback. The fixed helper opens a read snapshot before copying and has a600second default deadline. The smaller Snapback evidence-copy helper uses the same protection. A failed new staging operation preserves its existing committed destination; it retains its established cleanup of only its own temporary staging file. Old orphaned partials are not cleaned or overwritten.

The Snapback scheduler now checks the storage requirement of the whole declared database package before creating another small evidence attempt. The old preliminary check sized only the small observations database; the much larger main database was discovered later during augmentation.

For an explicitly authorized dated PHP capture plan, other storage allocations on its filesystem must preserve the normal2GiB reserve plus the plan's capture budget. The current plan reserves an additional1GiB on16December through16:45IST. Actual PHP recorder/reference writers use their own bounded capture allowance. A backup that cannot fit defers before allocating; it does not erase earlier evidence or pretend to have completed recovery. The allocation reservation expires after the dated comparison window; the evidence retention hold does not expire.

A single retired npm dependency cache under `.runtime/unified-verify-TUSmPi` was archived off-card, fully compared with its expanded source and SHA256 recorded before reclaiming234,328,064allocated bytes. The61,247,517byte archive remains private on the local root disk. This is generated dependency code, not a database, capture or research report. Its receipt is in the chat workspace's outputs/20261216-build-cache-preservation.json.

Validation:95 local and95 InstaBox backup, restore, scheduler, reservation and regression tests passed. The original concurrent-write regression failed before the fix. No private database, credentials or market tape was sent to InstaBox. No new full live-database backup was materialized just to test this change. Complete recovery acceptance for older interrupted attempts remains unverified; they are preserved.

Verification:
1. Check card free space and the dated capture plan's reservation, then call allocation admission without writing a new backup; a request consuming the capture budget must refuse.
2. Inspect the next scheduler cycle: insufficient whole-package capacity must fail before creating another attempt, with no success receipt invented.
3. Verify the backend release, paired-plan expected source pin and the08:00/09:20IST scheduled checks. Preserve all16December raw captures and reports under their retention hold.

No signal rules, broker authentication, live-entry authorization or order-protection behavior changes.
