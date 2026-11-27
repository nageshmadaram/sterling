# Combined candidate: independent witness verification

Candidate branch: `integration/arc-apex-safety-acceptance-20261127`.
Pinned source checkpoint: `de8ee922c65a8b242967678ce661b816b886b2b5`.
Original integration: `1f84680576f58a7b50d54a5efc86e3f6250a9b92`.
Main remains separate; no live activation, deployment, production enrollment or source-PR merge.

## Implementation

The independently retained storage-fault directory now has a create-only
identity anchor. All cooperating configured readers require the exact
`STERLING_STORAGE_FAULT_WITNESS_DIR` and
`STERLING_STORAGE_FAULT_WITNESS_ID` pair. An empty fallback mountpoint,
incomplete configuration, or mismatched/missing anchor fails closed.
Both variables are stripped from pytest bootstrap; integration tests explicitly
enroll disposable roots. The drawdown witness already rejects absent per-record
fingerprints; its independent storage provisioning remains separate.

The ID is an enrollment identifier, not a cryptographic hardware attestation.
Both settings entirely absent retain legacy behavior; a copied matching anchor
or loss of both retained stores is outside this protection. No production
directory was created, provisioned or inspected.

## Actual local test receipts

Executed in an isolated temporary package with Python 3.13.5 and pytest 9.0.2;
no application conftest, production config, broker, or other backend
dependencies were loaded. Copied exact source and test files from authenticated
GitHub and verified each Git blob SHA-1 before executing.

| File | Final Git blob SHA-1 |
|---|---|
| backend/app/services/storage_fault_witness.py | 25250ba1db1fc9b8f9a2f3e9c93cb634a3f2feec |
| backend/tests/unit/test_storage_fault_witness.py | e84155347f099dd25480ca8e6e4709a4bc6f25f7 |
| backend/app/services/kite_engine/drawdown_witness.py | 02ede634ab90ec85a76368f4a138d657028b2964 |
| backend/tests/services/test_drawdown_witness.py | 2557d3149a0b8b1e85a1513ce167c8a407f3db86 |

Before identity hardening, the complete two original witness test files
produced 20 passed in 1.45s. After hardening, both exact test files ran together:

```text
.......................                                                  [100%]
23 passed in 1.34s
```

The new test cases cover a replacement empty mountpoint with a surviving marker
on the retained volume, missing/mismatched configured identity, and create-only
enrollment. Existing tests exercised real SQLite rollback, WAL rejection,
filesystem atomic replacement and marker survival after a subprocess exits.
Three additional direct CLI subprocess checks passed: incorrect confirmation
refuses creation; correct confirmation creates an anchor with the emitted ID;
a repeat enrollment refuses and preserves its bytes.

The earlier 20 are included in the updated 23, not additive. These are
dependency-free module tests, not an integrated backend or frontend receipt.

## Remaining acceptance

The full locked CPython 3.12 / Node 22 environment is unavailable in this
session. The dedicated machine was retried and explicitly refused due to empty
machine credits. Use the existing
[offline acceptance runner](verify_arc_offline.sh) from a disposable, exact
candidate checkout with a dedicated locked Python 3.12 virtual environment,
locked frontend dev dependencies, no runtime dotenv/credentials/live mounts
or control sockets, and network namespace isolation. Pass the current pinned
candidate SHA, the absolute venv Python path and an unused absolute evidence
directory outside the checkout. Keep all resulting logs and XML receipts.
Do not substitute the isolated witness tests for integrated acceptance.

Remaining: integrated regression, frontend typecheck/build, actual independently
retained storage provisioning and drills, wider database rollback policy, fresh
broker and economic acceptance. The four component PRs remain open; the combined
branch owns subsequent integration-only fixes. Reconcile any new component
commits before release; do not overwrite these fixes with old snapshots.
