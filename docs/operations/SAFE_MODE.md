# Safe mode

Safe mode is one switch that means **take no new risk**.

## What it does and does not do

Blocks:
- opening any new position

Never blocks:
- closing a position
- repairing a stop-loss
- adjusting or repairing a hedge
- reconciling with the broker
- recording market data
- anything you need in order to inspect the system

That distinction is deliberate. A safety feature that prevented you from getting
out of a position would be more dangerous than whatever triggered it.

## Checking it

```bash
cd ~/Sterling && ./scripts/sterling-safe-mode status
```

## Turning it on

```bash
./scripts/sterling-safe-mode on "unexplained position in the Kite app"
```

Always safe to do. If you are unsure whether something is wrong, turn it on.
Nothing is lost by sitting out a session.

## Turning it off

```bash
./scripts/sterling-safe-mode status
./scripts/sterling-safe-mode off --ack --revision REVISION --reason "reviewed cause"
```

Replace `REVISION` with the Safety revision displayed by the status command.
Do not reuse an earlier revision if the safety state changes. The CLI uses the
same local recovery checks as the API. `--ack` is required, and it means: *I looked at the problem and it is resolved.*
Sterling refuses without it. If safe mode was triggered automatically by a real
condition, Sterling will also refuse until you acknowledge it explicitly — a
script cannot clear it in order to keep trading.

## Turning it off from the app

The trading controls in the app have a **Resume trading** button that appears while
safe mode is on. It asks for a short reason and, for an automatic trigger, a tick to
say you looked at the problem and it is resolved. It needs an administrator login.
Sterling records who lifted it and when, next to the state file
(`data/safe_mode_audit.jsonl`). The same action is available over the API:

```
GET  /api/v1/ops/safe-mode          what lifting it would require
POST /api/v1/ops/safe-mode/resume   {"confirm": "RESUME TRADING", "reason": "...",
                                     "acknowledge_investigation": true,
                                     "state_revision": "<reviewed state_revision>"}
GET  /api/v1/ops/live-status        safe mode, live execution, recovery, exposure freshness
```

Use the `state_revision` from the safety state the operator actually reviewed. Do not
fetch a replacement revision at submission time. Missing or stale revisions are
refused; review the latest conditions and acknowledge again. The API also reruns
local recovery checks and refuses an unreadable or unresolved local state even
with acknowledgement. Local cleanliness is not fresh broker reconciliation or
proof of whole-database freshness. Clearing SAFE_MODE alone does not authorize
new entries. Existing recovery, broker and risk gates apply.

## First start

A machine that has never run Sterling has no state file, which reads as safe mode.
A deleted safety file looks identical to a first installation. Startup never
creates a NORMAL file automatically, even when local cleanliness checks pass.
It reports the blockers or `operator_ack_required` and leaves entries blocked.

Before explicitly acknowledging recovery, establish why the file is missing,
preserve any available safety evidence, verify database integrity and freshness,
reconcile the journal against current broker positions and open orders, and
confirm protection for existing positions. If these checks cannot be completed,
keep SAFE_MODE and the durable execution halt engaged. On a verified first
installation or a reconciled recovery, the authorized operator can use the
existing acknowledged resume action above. Other admission gates remain in force.
Local cleanliness is not proof against a database snapshot rollback.

## The live-execution kill switch

`STERLING_LIVE_EXECUTION=0` (or `false`, `off`, `no`, `disabled`) stops every new
entry across all strategies. Any value that is not recognised also stops entries.
Exits, protective stops and reconciliation keep working. Unset or blank keeps
entries off. An explicit `1` allows entries subject to every other safety gate;
do not enable it during readiness validation.

## What turns it on automatically

| Condition | What it means |
|---|---|
| `UNKNOWN_BROKER_EXPOSURE` | The broker shows a position Sterling does not know about |
| `POSITION_MISMATCH` | Sterling and the broker disagree about what is held |
| `RECONCILIATION_FAILURE` | The two could not be reconciled at all |
| `PROTECTION_MISSING` | A position has no stop-loss |
| `PROTECTION_FAILURE` | A stop-loss was requested and did not become active |
| `EVIDENCE_WRITER_FAILURE` | Sterling cannot record what it is doing |
| `MARKET_DATA_INTEGRITY` | Market data is missing, stale, or nonsensical |
| `RUNTIME_IDENTITY_MISMATCH` | The running code is not the released version |
| `UNRESOLVED_ORDER` | An order's outcome is unknown |
| `EXECUTION_DISCREPANCY` | Fills differ from expectations by an abnormal amount |

## It survives restarts

The state is a small file on disk. Restarting Sterling, rebooting the machine,
or reinstalling will not clear it. This is on purpose: restarting is the first
thing people try when something looks wrong, and a safety switch that a restart
silently cancelled would be worse than no switch at all.

If you ever need to read it without starting Sterling:

```bash
cat ~/Sterling/data/safe_mode.json
```


## Independent storage-fault witness (optional)

For installations with independently retained storage, set
`STERLING_STORAGE_FAULT_WITNESS_DIR` to a private, existing absolute directory
outside the trading database and safety-file restore scope. Use the exact same
mount and configuration for every cooperating backend and operator process.
Provision and independently verify the mount before launching services; an empty
directory left behind by an unmounted volume is not independent storage.
On the verified mounted volume, provision a regular file named
`.sterling-storage-witness-id` containing exactly one 32-character lowercase
hexadecimal identifier followed by a newline (for example, generate an identifier
with `python3 -c 'import uuid; print(uuid.uuid4().hex)'`). Set
`STERLING_STORAGE_FAULT_WITNESS_ID` to that same identifier in every cooperating
process. Keep the file outside the database restore scope; create it only during
authorized offline provisioning, never on startup or to bypass a failed check.
A missing, unreadable, non-regular, symlinked or mismatching identity file blocks
admission and release. A partially configured environment also blocks. Existing
opt-in installations must provision the identity before upgrading; fully
unconfigured installations retain legacy behavior.

On a storage failure, Sterling attempts to create a unique pending marker
before writing the normal SAFE_MODE record. All configured readers treat a
pending marker or an unavailable configured directory as a storage blocker.
The originating process may retire its own marker only after a successful
SQLite reopen and a durable SAFE_MODE engagement. Other processes cannot
automatically retire an abandoned incident. A marker is not a live authorization
record, and protective exits remain permitted.
If marker retirement cannot be verified after reopening SQLite, the local
admission block is retained and reopening is retried with backoff. An ambiguous
retirement (for example, a failed directory sync after unlink) still requires
operator investigation; a missing marker is not automatically treated as a
successful retirement. A non-storage SQLite error during an existing recovery
incident (such as a transient lock) also schedules another attempt without
creating a new incident or releasing the halt.

If a process dies with a pending marker, preserve the marker and database
evidence. Keep SAFE_MODE and the durable execution halt engaged, stop all
writers, independently verify the mount and actual database identity,
reconcile the journal with current broker orders/positions and protection,
and investigate the incident. Only after authorized offline recovery and
verified durable halt may the operator archive the specific abandoned marker
outside the configured directory. Do not delete all markers or unset the
configuration to bypass a fault. Restart with the brakes still engaged and
review current recovery status before any separate release decision.

This is a cooperative, opt-in latch, not a tamper-proof authority: it cannot
guarantee persistence if both the independent marker write and the ordinary
halt write fail before process death. An unset or differently configured
environment does not see the independent markers. It does not detect unrelated
database rollback or independently authenticate physical mount identity. The
identity file detects an ordinary empty fallback directory, not a copied identity
file or simultaneous loss of both configurations. Marker creation, inspection,
retirement and directory fsync use the same verified directory descriptor;
replacing the configured directory during these operations is checked before
success is returned, and final-component directory symlinks are refused. This
is not proof of physical mount authenticity and cannot prevent a mount change
after the final observation. Production provisioning and cross-process recovery
drills are required before relying on it.
