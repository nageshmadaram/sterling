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


## Restore installation boundary hardening

Source checkpoint `632463f235756b1628e3344319a5b6d80d8af900`.
The existing `snapback_backup.restore_backup` function now rejects source
and destination SQLite WAL/SHM/rollback-journal sidecars, symbolic-link
files and identical source/destination file identities (including hard links).
It compares source and destination metadata again after staging the verified
SQLite bytes, fsyncs the staged file before replacement and fsyncs the
destination directory after replacement. A directory fsync failure is an
uncertain installation outcome, not a verified success. This operation
requires all writers to be stopped; it is not a lock against noncooperating
external writers or an automated live recovery authorization.

Nine regression cases were added to the existing Snapback backup test file.
Actual isolated execution: twelve grouped scenarios passed against the
exact remote restore functions fragment (4470 characters, FNV-1a 267ed6f4)
with real temporary SQLite files, real filesystem operations, and the copied
checksum helpers. The scenarios were source and destination WAL/SHM/journal
refusals (six), changed destination, same-file/hardlink aliases, symbolic-link
destination, successful restore, invalid checksum, and a late destination
sidecar. The copy operation was wrapped only to inject the relevant races.
No production database was accessed. The complete application pytest file
and integrated test suite remain unexecuted in the locked environment.

This protects the installation boundary of this function, not arbitrary
manual copies or database-wide anti-rollback. The earlier independent drawdown
preflight and external recovery review remain separate prerequisites.


## SAFE_MODE exact-snapshot review and strict record parsing

Source checkpoint `6bcc6759aef6d8f85932e0b814334ff1087a61f9`.
The review revision is derived from the exact bytes decoded into the displayed
safety state. A changed file during review yields an unavailable state and no
revision. The reader opens a bounded regular-file snapshot, refuses symbolic
links, nonregular files and files larger than 1 MiB, and compares file identities
before and after reading. Duplicate JSON keys, nonstandard JSON constants,
NORMAL with a recorded entry time, and triggerless SAFE_MODE are rejected as
ambiguous or contradictory. A malformed but readable file still has a digest
so explicitly reviewed recovery can identify its exact bytes; an unsafe or
unreadable file cannot issue a revision.

Added 12 parameterized regression cases and updated the existing changed-file
review test. Actual local execution: 16/16 isolated cases passed using the
exact remote methods fragment (6006 characters, FNV-1a `2b0f14f5`, source blob
`4518b626051eb09497e3a9a898e507ffa5f1bce4`), real temporary filesystem objects
and a stand-in state class and storage overlay. Cases covered six ambiguous
JSON records, five unsafe file types/sizes, absent record, valid legacy NORMAL,
valid halt with digest, concurrent change during decoding, and stale revision
refusal. Python 3.13.5; full application pytest not executed. No live state
was read or changed. Digest identity is not independent rollback attestation;
external writers restoring older matching bytes remain outside that guarantee.


## Retry-safe durable halt and witness recovery

Source checkpoint `d1f02dfefd06f16f4d295e52ce6832a7396cb989`.
Every storage-fault recovery now renews durable SAFE_MODE before clearing its
in-process incident, including incidents whose first halt write succeeded.
Witness creation failure is recorded explicitly (even with an empty exception
message); disabling configuration after that failure cannot certify recovery
of the current incident. Recovery retries marker creation, retains ownership
if retirement then fails, and schedules another reopen when retirement fails.
A missing marker following an uncertain unlink/fsync is not automatically
considered retired. An authorized offline investigation is still required.

Four application regression cases authored. Actual local isolated execution:
7/7 grouped cases passed using exact remote recovery functions (5183 characters,
FNV-1a `fd91df5b`, db.py blob
`3c9c84a1cb050e7adf380b4691b84c5be716a9d2`), Python threading locks,
temporary marker files, and mock witness/notification/timer/SAFE_MODE
callbacks. Verified renewed halt, failed renewal, retirement failure and retry,
configuration downgrade refusal and recovery, empty exception preservation,
stale generation refusal, and ownership retained across retirement failure.
These are not full database or application regression tests.

The error memory is process-local; it does not guarantee cross-process
visibility if both independent marker persistence and durable halt persistence
failed. No live state, credentials or production database were accessed.
