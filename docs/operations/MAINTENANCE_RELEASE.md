# Controlled maintenance updates with new entries blocked

This process updates a healthy installed service. It is not the go-live/start
sequence and never clears recovery, SAFE_MODE, the kill switch, or changes
trading settings. Ordinary `sterlingctl start` and all broker entry gates remain
unchanged. Use it only for an explicitly authorized maintenance deployment.

1. Record the running backend health SHA, published UI SHA, active service PIDs,
   configuration checksums, SAFE_MODE bytes and durable global halt. Require a
   clean source checkout and reviewed fast-forward main candidate. Validate the
   exact candidate, release explanations and work record before merging.
2. Preserve any older frozen `data/manifests/release.json` and its complete
   `strategies` directory in a dated immutable archive with checksums. Never
   relabel historical evidence, edit a backup to match, or reuse/move a tag.
   When the stored release differs from the running build, explicitly archive
   it, then use the existing `freeze` process on the exact running SHA with a
   new immutable rollback tag. This records the actual current contract; it
   does not enable a prospective experiment or change strategy parameters.
3. Create a fresh full backup using the running process's configured paths.
   Use a mounted recovery disk if local headroom is limited. Run isolated
   restore verification. All checksums, database integrity, row/schema counts,
   coverage, live release identity and physical frozen lane files must pass.
   Retain the original unsuccessful backup/proof as history.
4. Run `scripts/sterlingctl maintenance-check BACKUP_DIRECTORY RESTORE_DIRECTORY`
   using the reviewed candidate tooling and the running environment. It must
   pass immediately before restart. It requires zero Sterling-managed positions
   and unresolved intents, fresh readable live broker inventory with no managed
   or external automation, existing SAFE_MODE, initialized durable global HALT,
   and a passing rollback restore for the backend SHA answering health.
   Known externally held positions are reported and retained. Unknown is refused.
5. Check at least 2 GiB local reserve and preserve a verified UI rollback. Write
   the exact target SHA and reason in `backend/logs/restart-reason`. Promote only
   clean reviewed main source with a fast-forward update; restart the existing
   `sterling-backend.service` through systemd, never create a second engine.
   No release or maintenance step grants entry authority. If restart health fails,
   restore the recorded source SHA and restart the same service; do not restore
   an older database over live state or change safety controls.
6. Confirm backend health reports the exact candidate SHA, the existing broker
   session remains available, SAFE_MODE bytes/global HALT/configuration remain
   intact, and a fresh inventory preserves positions/orders/automation. Report
   any recovery-state changes made by normal startup separately.
7. Archive prior release manifests as in step 2 and freeze the new exact tagged
   build. Take and prove a new post-freeze full backup. Publish the immutable
   frontend through the existing publisher compatibility gate; verify local and
   public health/build/changelog SHA and the actual release explanation.
8. Verify the disconnect UI with isolated fixtures. Never call live broker
   logout as a test. Record physical-device or live UI checks not performed.

Egress, funds, market freshness, notifications, external exposure and other
go-live failures remain visible and continue to block new entries. Do not fund
the account, flatten positions, alter broker allowlists or release controls to
make a maintenance update pass. A maintenance pass is not trading readiness.
