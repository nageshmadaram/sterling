# Sterling administrator archival — migration and release gate (2026-11-18)

Status: **implementation draft; NOT production approved**. This document is a checklist, not evidence of execution.

## Why both account operations must exist

- `DELETE /api/v1/auth/users/{id}` **continues to suspend login**. Earlier mobile/PWA bundles call DELETE from a button labelled "Suspend login"; changing the meaning of DELETE would cause unintended irreversible archival during a backend-first release.
- `POST /api/v1/auth/users/{id}/archive` requires designated admin authorization, a body containing the exact `confirm_username`, and an explicit destructive frontend confirmation. The response includes `archived:true` only after a committed transaction.
- Do not repurpose DELETE until all older frontend/PWA clients have been demonstrably retired; there is no present plan to do so.

## Additive SQLite migration

1. `user_store._init_table()` runs `BEGIN IMMEDIATE` and adds nullable `users.archived_at_ms` if missing. Existing records remain active/inactive as before (`NULL` = not archived).
2. Three idempotent triggers prevent legacy/rollback writers from reactivating, replacing, or deleting archived identities. The archived row, its ID, and audit/journal references remain.
3. Archiving uses one `BEGIN IMMEDIATE` transaction. It revokes sign-in/password/MFA, feature and configuration grants, Telegram grants/links/destinations, and stored web-push subscriptions (where the table exists), and records `user.archive` + an outbox event.
4. An account cannot be archived if it is the designated administrator, has any Kite broker account still assigned, has unresolved canonical order/reconciliation/projection state, or has a legacy Telegram delivery lease in flight. No position, GTT, order intent, or broker credential is detached by archival.
5. The username is replaced with a non-identifying tombstone and may be assigned to a **new** account ID after archival. Authentication resolves identities from the persisted table, not a worker-local copy.

## Release gates — all mandatory

1. Record exact PR head, merge base, branch protection, review approvals, active SAFE_MODE and SHADOW/HALT flags, and any release-ref override. Do not bypass required checks or reviews.
2. Record a consistent **online SQLite backup** (SQLite backup API, not a raw copy of a live WAL file) of the exact production state location after resolving `STERLING_DB_PATH` from the running service. Verify the backup with `PRAGMA quick_check` and an isolated restore drill. Protect credentials in the backup; never upload or log its contents.
3. On a disposable copy of the pre-migration database, run initialization twice; confirm the original user row count, IDs, roles and active flags are unchanged, `archived_at_ms` exists, and triggers are present. Test rollback/upgrade against the actual production schema.
4. Execute focused regression tests and a frontend build on the proposed SHA:
   `pytest -q tests/test_sterling_users.py` from backend;
   `npx vitest run src/components/kite/__tests__/SterlingUsersPanel.test.tsx src/components/admin/__tests__/Administration.test.tsx` and `npm run build` from frontend.
5. Obtain independent security/release approval for the exact SHA. Confirm old frontend/PWA DELETE suspends, new POST archives, and a stale/unmatched API response cannot claim archive success.
6. Merge only when GitHub reports branch protection satisfied, no unresolved required reviewer objections, and exact checks/evidence are present.
7. Publish the **verified merged** SHA to frontend and backend using the existing publisher after checking `STERLING_PUBLISH_REF` and pinned entrypoints. Do not change trading/position/GTT state. Keep live routing unauthorized.
8. Re-read backend process SHA, manager release SHA, public Cloudflare release SHA, and PWA asset identity. Verify all match the merged SHA, old cached clients still suspend via DELETE, and POST archive works in a disposable test tenant with no broker/intent/lease ownership. Audit the result.
9. Test restoration of the archived identity's audit/journal records and any required recovery posture. Verify that dangerous broker operations remain disabled.

## Rollback constraints

A database with committed archival tombstones must **not** be restored to an older backend as an assumed fully compatible rollback: older API versions may display tombstone identities in the directory, even though the triggers prevent reactivation. Use only an explicitly reviewed compatible rollback build, or suspend affected admin surfaces until compatibility is restored. Do not drop the new column or triggers to force downgrade. Do not overwrite newer broker/order journals with a pre-release database backup.

## Verification ledger (not yet satisfied)

- Exact runtime test execution: **UNVERIFIED**.
- Historical GitHub workflow status on initial PR head: **FAILED**; cause not established.
- Independent PR review: **MISSING**.
- Restore rehearsal and production backup: **UNVERIFIED**.
- Merge: **NOT PERFORMED**.
- Deploy/publication: **NOT PERFORMED**.
