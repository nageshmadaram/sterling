# Product-keyed inventory migration preflight

Current canonical identity is (account_id, uid, symbol); intended key adds exchange and product. Changing the primary key alone would invalidate symbol-keyed inventory reads, reconciliation, account removal guards, execution monitoring and risk admission.

Implemented offline read-only feasibility report:
- Exact product evidence from retained raw fill or matching canonical order journal; unknown, contradictory and foreign evidence is refused.
- Independent Decimal average-cost replay per product key with per-increment realized-delta comparison, open quantity and cost-basis comparison, order watermark and timestamp validation.
- Report unsettled intents, missing signed fills (except the intentionally separate Gamma path), retained conflicts, multiple active product keys, signed/additive overlap and duplicate additive ownership.
- Bounded row reads, identifier-free aggregate report, no application imports, no schema edits or live broker calls. Exit 0 is PREFLIGHT_CLEAR, 2 is BLOCKED; cutover_authorized is always false. Offline self-contained backup only, never the running database. Refuses SQLite sidecars; immutable read mode assumes a genuinely stable complete backup, which the caller must establish. This tool is not an economic or broker-position certification.

## Executed tests

18/18 stdlib unittest cases passed twice in a local disposable Linux runtime against exact source and test blobs:
- script 5a58a2819f3b655f864cbf560b0b081bc764b6ea (commit 6c85398129ce26a8891ed0b3db01895dae84d211)
- test 6f85ad455c1f892ab250160cb068dac9056fec7e (commit ba8ec9885f537d42cef4359b845eed6f9952c18)

Both local files matched git hash-object to the returned GitHub blob IDs; Python compilation succeeded on the initial script. Tests exercised sequential MIS/NRML histories, simultaneous product exposure, canonical fallback, raw/journal contradiction, owner mismatch, terminal watermark, missing timestamp, timestamp ties, cumulative amounts, projection mismatch, unsettled intents, retained conflicts, duplicate additive ownership, account isolation, row limits, CLI exit status and byte-identical read-only snapshot behavior. Fixtures are minimal SQLite schemas, not full production data.

Run from this directory: python3 -m unittest -v test_audit_product_key_migration.py

Run preflight only on a verified offline SQLite backup:
python3 audit_product_key_migration.py --snapshot /absolute/path/to/offline-backup.db

## Cutover still incomplete

No actual production backup inspected. No migration or runtime write/read path cutover implemented by this pass. Before implementation, establish real snapshot blockers; then introduce exact product identity through every durable write/read/lease path, plan transactional backfill and rollback, reconcile per-increment PnL and full broker position key, verify every caller and run full integration on copied data. Do not impute missing product or discard historical conflicts. Cloud execution remains previously blocked; no new host regression results received. No merge, deployment or broker permission change.
