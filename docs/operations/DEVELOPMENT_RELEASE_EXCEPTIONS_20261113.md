# Sterling development release exceptions — 13 November 2026

Status: FEATURE BRANCH ONLY; not merged or deployed. Owner: Sterling operator.

Purpose: prevent application releases from being blocked by arbitrary tenant login state, without making live trading or protective recovery unsafe.

## Implemented scope

DEV-BROKER-FREE-01 allows the missing *broker inventory* requirement to be waived in a synthetic-only development maintenance check, but **not** for any live Kite registry.

Necessary conditions:
1. Explicit STERLING_DEV_BROKER_FREE_MAINTENANCE=sandbox-only-v1.
2. Configured environment == development.
3. STERLING_LIVE_EXECUTION explicitly OFF.
4. Every broker registry account, including inactive and legacy-paper accounts, is a synthetic simulation account.
5. Local positions and unresolved intents are zero.
6. SAFE_MODE is on, durable global HALT is active, and verified isolated restore and exact running-backend SHA match are present.
7. Exception usage is appended to state-root/development_release_overrides.jsonl with timestamp, running/backup SHA, scope and production approval false. Failure to append blocks authorization.

The override is off by default. No To-do item or UI setting independently authorizes release, broker routing, account deletion, or actual service restart.

## Current host: exception NOT applicable

- Backend is 56e9300fa23a6b33861dcb99431a8c5e3cf7f077; latest merged main at time of inspection was 7061562f8622810b10ea6583404eac88fe659509.
- Frontend ca2098cd95601a402bebb12292644f029884dd80 was previously verified published.
- Two active LIVE-mode Kite profiles exist: one missing token, another locally within recorded expiry but unverified with broker.
- Four paper profiles skipped, zero local open positions and unresolved intents, SAFE_MODE/HALT active, backup and isolated restore passed.
- Broker inventory is UNKNOWN. Current live-profile backend restart remains blocked; do not delete/disable profiles to bypass.

## Application To-do implementation

New Overridden Rules tab in the existing per-user To-do, backed by the existing todo_items and append-only todo_events. It is NOT a separate tracker.
The idempotent scripts/seed_overridden_rules_todos.py creates named restoration tasks on the operator's actual configured runtime database, marks them later, records actor ai and reads them back. Run after merging/publishing with the installed backend runtime Python. It cannot mutate broker accounts or release gates.

## Deferred tasks to complete before production

| ID | Requirement | Current state |
| --- | --- | --- |
| D01 | API/web publication decoupled from execution-worker restart | Not implemented |
| D02 | Tenant-scoped broker login, inventory and recovery | Not implemented |
| D03 | Fencing leases, crash-safe journal and unknown-order recovery | Required; no safety waiver |
| D04 | Synthetic-only simulation environment and independent data stores | Partially scoped by DEV-BROKER-FREE-01 |
| D05 | Replace global broker-flatness as an application rollout gate | Partial: synthetic-only exception |
| D06 | Archive/delete connection separation with audit and recovery | Not implemented |
| D07 | Time-bounded procedural CI/CD/review waiver ledger and expiry | Not implemented |
| D08 | Database expand/contract compatibility, canary, blue-green, rollback | Not implemented |
| D09 | Privacy-safe health, readiness, deferred-rule and exception observability | Not implemented |
| D10 | Hosted exact-SHA CI, independent security review, regression and chaos tests | Deferred by development request |
| D11 | Release compatibility and public backend SHA verification | Blocked pending safe path |

## Production reactivation acceptance criteria

1. One disconnected tenant must not stop API/web release or a different tenant's authenticated worker; no broker-owned protective process may be interrupted.
2. Demonstrate safe account-scoped handoff with live positions, outstanding GTTs, partial fills, unknown-order outcomes, disconnect and rollback.
3. Verify old and new API schema/client compatibility, no duplicate orders, no unmanaged orphan protection, and no cross-tenant access.
4. Make explicit development exceptions expire; prove the production configuration rejects them and requires reviewed independent sign-off and full tests.
5. Preserve app To-do history, reconcile pending entries with real saved IDs, and verify the live deployment SHA rather than assuming merge implies deployment.

Release status: documentation + scoped code under review. No production service restart or broker operation was performed by this change.
