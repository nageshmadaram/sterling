# Verified duplicate recovery retention

`python -m app.core.recovery_mirror --retain-duplicates` runs retention only
after the existing mirror operation succeeds. All existing repository IDs,
mount checks, private credentials and encrypted scratch requirements apply.

Retention preserves every snapshot referenced by a canonical recovery receipt,
the newest three snapshots, unique data trees, and snapshots with additional
tags such as pins. It considers only unreferenced aliases of an exact canonical
tree with the same source path, tags, hostname and username. It does not infer
redundancy from age, row counts, latest database contents or strategy summaries.

Before forgetting an alias, it freshly restores the retained primary snapshot
and its exact independent copy, runs existing full recovery proof, compares
restored byte inventories, checks the original manifest identity, and rechecks
mounts, snapshots, receipts and the candidate plan. Unknown size, insufficient
space, missing independent copy, changed identity or failed recovery stops work.

A durable private retention receipt is written before mutation and updated
afterward. Failed or partial forget operations are explicitly recorded for
reconciliation. No success receipt is fabricated after a failure.

The operation uses the existing capture lock and Restic's command locks. Other
administrative writers must honor Sterling's coordination; an unrelated
external command can still delete a recovery point independently.

The implementation forgets only redundant snapshot metadata references. It
never runs `prune`, deletes live/captured databases, removes receipt-referenced
backups or expires unique market history. Consequently it may reclaim very
little space. A growing unique dataset needs additional capacity or a separately
verified archive policy, not age-based deletion.

For an observational plan, call `retain_duplicates(..., apply=False)`, the
Python API default. Planning does not run restore proofs and reports
`CANDIDATE_NOT_VERIFIED`; it is not deletion approval or recovery certification.

When the configured primary backup drive is absent, the mirror service's
existing mount preconditions prevent both mirroring and retention. Reconnect
the actual configured drive; never substitute another mount or repository ID.
