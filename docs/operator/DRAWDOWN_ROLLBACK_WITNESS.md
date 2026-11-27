# Independent SuperTrend drawdown witness

This is an opt-in additional authority over the persisted drawdown record, not
a general database generation counter. It detects a changed or missing drawdown
record after database restoration, provided the independently retained witness
survives and remains configured. It cannot detect a rollback that preserves that
record byte-for-byte or restores both stores to matching older versions.

## Enrollment and release

1. Engage SAFE_MODE and the durable global HALT. Preserve the current database,
   witness (if any), and audit evidence. Keep broker exits and protection available.
2. Confirm the actual broker account, positions, open orders, protection, journal,
   drawdown peak and latch against independently retained evidence. A checksum or
   local cleanliness check alone is not sufficient.
3. With the backend and all database writers stopped, create a private directory
   on independently retained storage, outside all database rollback/restore
   destinations. Make it accessible only to the backend service account and
   authorized recovery operators. Keep this mount available across reboot.
4. For every applicable tenant, run the create-only enrollment tool using the
   exact reconciled database and tenant ID:

   ```bash
   python3 backend/app/services/kite_engine/drawdown_witness.py \
     --database /absolute/path/to/verified.db \
     --witness-dir /absolute/independent/witness-directory \
     --uid EXACT_TENANT_ID \
     --confirm STOPPED_AND_RECONCILED_BASELINE
   ```

   The confirmation is an operator assertion, not an automated proof that writers
   are stopped. The command opens the database read-only and checks its SQLite
   integrity. It refuses to overwrite an existing witness. Enroll virtual
   tenants separately if they use this breaker. An absent record is acceptable
   only for an independently verified never-initialized tenant.
5. Configure `STERLING_DRAWDOWN_WITNESS_DIR` to that exact absolute directory in
   every backend writer environment. Verify the mounted directory, service
   identity, exact release, and enrollment coverage before restarting.
   An unset variable retains legacy behavior; do not unset it to bypass a fault.
6. Verify drawdown status and the current database/witness pair while maintaining
   both global safety brakes. No step in enrollment grants live authority.

## Controlled restore

Keep the witness outside the restore set. Never replace a surviving witness with
a copy from the same database backup. A mismatch is evidence of uncertainty:
preserve both versions, keep safety brakes engaged, and reconcile current broker
and independent historical evidence. Ordinary drawdown reset refuses a mismatch.
Restore the exact independently verified record that matches the retained witness
only through an authorized offline maintenance process. If that cannot be proven,
retain the halt and escalate; no automatic re-enrollment or repair is provided.

The witness is advanced under the SQLite writer transaction before commit.
A crash between file replacement and SQLite commit may therefore leave a mismatch
even without a rollback. This availability cost is intentional. Recovery requires
evidence rather than guessing which copy is correct.

## Acceptance

Before enabling the configuration in production, exercise isolated older snapshot
restore, missing witness directory, corrupt witness, interrupted commit and tenant
isolation, plus integrated application tests and a host-level restore drill.
The witness only covers SuperTrend drawdown records, not every safety-sensitive
table. It assumes cooperating writers and independently retained storage; it is
not an adversarial tamper-proof ledger or a general cross-store recovery engine.
