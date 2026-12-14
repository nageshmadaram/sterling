# Storage admission and strategy research acceptance

## Storage audit scope

This audit covers the expensive workflows used by the requested Sterling queue.
Capacity checks reserve physical headroom before allocating temporary files or
writing research batches. They do not reserve blocks against unrelated writers;
native filesystem failures still stop operations. Unique history is never
deleted to make an operation fit.

| Workflow | Admission and recurrence controls |
|---|---|
| Immutable UI extraction, dependency installation, build and promotion | Existing publisher checks physical headroom before staging, dependencies and build. |
| Full backup, SQLite snapshots, declared-artifact copies and isolated restore proof | Allocation entry points now check estimated copies and reserve; SQLite progress callbacks recheck headroom. A failed proof reports failure without allocating its destination. |
| Restic capture/import, mirror and retention | Existing grouped allocation checks retained; direct materialization now independently checks immutable restore size before allocation and proof. Unknown sizes refuse work. |
| Legacy Snapback backup/restore | New prechecks and progress checks; each dated attempt has its own directory so repeated or concurrent attempts preserve earlier backups and abandoned partials. |
| Snapback offline dataset replay/checkpoints | Input byte bound retained; new run/checkpoint headroom checks precede expensive replay and atomic writes. Prior checkpoints survive refusal. |
| StepUp original research snapshot, capture, histories and reconstruction | Existing source-size-plus-reserve admission, deadline checks, per-write checks and bounded histories retained. Frozen capture plans are not silently repinned. |
| APEX scanner tape | Existing compressed-byte quota, free-space reserve, bounded queue and invalidation on loss retained. |
| APEX private paper research journal | New physical admission before journal initialization, frame batches and event writes. This does not change live order-protection persistence. |
| Extended PCR REST snapshots and passive stream batches | Existing global/account payload quotas retained; new independent physical SQLite/WAL admission before persistence. Existing capture-plan capacity controls remain separate. |

## Snapback V2 offline configuration

Use `research/snapback-v2-offline-settings.json` with the existing isolated
runner's new `--research-config` option. The file adopts the engine's documented
offline defaults: ₹100,000 hypothetical capital, one lot, 0.5% estimated stop
risk, one estimated variable cost point and ₹40 estimated fixed round-trip
cost. These are model assumptions, not an owner-approved live allocation or a
verified broker charge schedule. Capital/cost changes create a different hashed
research identity and checkpoint namespace.

The accepted configuration surface contains only finite numeric offline risk,
cost, quantity and target/stop settings. Account IDs, order-authority fields and
live settings are rejected. The runner fixes `auto_execute=false`, no hedge
orders, scalp mode and one-minute timeframe. It does not read or modify broker
sessions or the frozen daily prospective experiment. Explicit complete observed
input tapes are still required for any cost-adjusted result; no missing candles
or prices are manufactured. Preserve dated instrument-master provenance and
label historical comparator datasets separately.

## APEX original-source replay

New scanner tapes record the cached runtime commit, immutable application tree
and Python version when reproducible source identity is available. Their
point-in-time universe and original input clocks remain in the tape.
`replay(..., require_original_source=True)` refuses missing or mismatched source
metadata and adaptive challenger policies. Ordinary descriptive replay stays
available for historical tapes, with explicit provenance fields.

Matching source selection is not signed code attestation, original-output
parity, complete session coverage or broker execution. Reports explicitly keep
`original_output_parity_verified=false`; parity with original emitted outputs
needs an independently matched output reference. Earlier tapes without source
metadata cannot acquire original provenance retroactively.

## Market acceptance remains evidence-based

Software checks cover CE/PE direction, causal replay, PCR sampled depth/fees and
APEX admission/lifecycle/recovery behavior. The inspected current stores have
insufficient complete Snapback, StepUp Unified and PCR samples. A completed APEX
tape was descriptively replayed but does not establish original-source/output
parity or complete market coverage. Missing measurements remain unknown.

The existing original Unified capture and post-capture replay workflow remains
armed independently of routine publication. Only actual completed sessions can
close directional-accuracy and cost-adjusted market acceptance. No profitability
or live-entry authorization follows from a software pass or configuration file.
