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
