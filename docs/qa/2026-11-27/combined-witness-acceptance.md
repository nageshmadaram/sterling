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


## Emergency CLI halt and complete subprocess regression

Source checkpoint `37d81e4da55e1d27e4755e7ffa62cfc5662ed296`.
Emergency `safe on` no longer opens or migrates SQLite before engaging
SAFE_MODE. This removes a synchronous dependency on database initialization
from the halt path. Status and release still initialize and check the database;
the operator help now documents the required reviewed revision and reason.

Actual local execution of the complete repository CLI regression file, copied
with its script to a disposable directory without the application conftest:
`bash -n scripts/sterling-safe-mode` succeeded; Git blob SHA-1 matched both files.

| File | Verified Git blob |
|---|---|
| scripts/sterling-safe-mode | 0f25a57db893ae5b9eca87b1da868695106c865c |
| backend/tests/unit/test_safe_mode_cli_recovery.py | b39885462c1072fac3772ae681156eff9d62ff00 |

```text
...........                                                              [100%]
11 passed in 11.58s
```

Python 3.13.5, pytest 9.0.2. The actual Bash/Python command ran in real
subprocesses using the repository test file's isolated stub services and
temporary state. Two additional parameterized cases cover a database
initialization exception during status and emergency halt. This replaces the
previously timed-out CLI subprocess attempt with a passing receipt; it is
not proof of real DB/runtime integration or production emergency-stop latency.
No live state or broker was touched.


## Consolidated acceptance-runner preflight correction

Source checkpoint `4d8249d29cc4fd972e8e29f9b987823c5c629083`.
Apex #875 was independently merged into main at
`be05551a7a85d5f35366b3c938e9d68eb95b796b`; integration reconciled that exact
tree without changing candidate bytes at
`971678b360a2476acc2ba922d152c17930a16d17`. Three component PRs remain open.

The offline runner now refuses all non-template dotenv variants at the
checkout, backend and frontend roots, including dangling symlinks and unsafe
template links. The inner Bash command exits if its per-command network
namespace setup fails. The frontend dependency stage checks installed direct
dependency versions against the lock, in addition to npm ls, and checks for
the actual Tailwind CLI dist/index.mjs entry. This targets the previously
reported missing Tailwind CLI artifact; it does not repair a host install.
The check is not an independent full transitive lockfile attestation.

Actual local execution: copied the complete remote runner and verified
Git blob SHA-1 `8a7a7c1f14ca2be8daf07911a3d1c1b3738f1b95`, then ran
`bash -n` successfully and ten isolated fixture cases:
valid orchestration; .env.production; .env.test.local; .envrc; dangling
dotenv link; allowed regular .env.example; unsafe template symlink;
failed per-command loopback setup (compile stage did not execute);
direct lock mismatch; missing Tailwind CLI entry. All ten passed.
Used real Bash, Node 22.16.0, temporary Git repositories and filesystem
objects, with deliberately stubbed namespace transport, ip, Python
application/lock commands, npm and tsc. No actual network namespace or
application regression was certified by these fixture cases.

Local Python is 3.13.5, Python 3.12 is absent, and local DNS could not
resolve github.com. The connected execution box was observed hibernated;
prior execution explicitly refused for empty credits. Full exact-candidate
application acceptance remains blocked here. Use the updated offline runner
in a disposable checkout with the locked Python 3.12 virtualenv and complete
frontend dependencies. Do not copy production dotenv, credentials, live
state or service-control sockets into QA. Keep live permissions unchanged.


## Complete SAFE_MODE record-integrity regression and interrupted NORMAL fence

Source checkpoint `ec173dba1c04ee5ac8b4bbeb7d6f87eeaf27caa1`.

Executed the complete existing 42-case record-integrity pytest file against
the exact prior service and witness modules at candidate
`2a5484a0e413eacd6325e119a9af8a5e2fceac2e`: 42 passed in 0.20s.
A separate actual fault injection reproduced an unsafe publication:
directory fsync failed after replacing the safety JSON with NORMAL; release
raised OSError but a subsequent reader saw NORMAL.

Implemented a create-only, synchronized pending NORMAL marker before
publication. Readers reject pending transitions and issue no review token.
The marker is retired only after the new record is synchronized. Explicit
SAFE_MODE engagement can recover a pending transition while retaining an
investigation-required trigger. A cleanup sync failure after durable
publication can cause a conservative halt on restart.

Reran the entire expanded test file in a disposable local Python 3.13.5
package with pytest 9.0.2, disabled plugin autoload, stub database-health
module and absent notification service, real witness module and real
temporary filesystem operations. All three complete source/test files
were independently verified by git hash-object before execution:

| File | Git blob |
|---|---|
| app/services/safe_mode.py | fe94e221fbf388dad596fb8ed8dbdb7f0e72c8df |
| app/services/storage_fault_witness.py | 25250ba1db1fc9b8f9a2f3e9c93cb634a3f2feec |
| test_safe_mode_record_integrity.py | e4beb7c4051a29eb6526dbabf832930c1d995530 |

```text
.............................................                            [100%]
45 passed in 0.25s
```

The three new cases exercise post-rename sync failure with restart-style
reader, pre-publication marker sync failure and successful retirement.
The earlier 42 are included in the 45, not additive. This is complete
module-level pytest, not full locked application regression. Main and
production were not modified by this work.

Latest main CI at `be05551a7a85d5f35366b3c938e9d68eb95b796b`:
runs 45996777321, 45996777270, 45996777278 and 45996777320 completed
with failure (9 failed jobs, 1 cancelled, 5 skipped). Four sampled job
IDs 140498022200, 140498022573, 140498021699, 140498048306 returned
empty step lists and HTTP 404 BlobNotFound for logs. Root cause unconfirmed;
no actual test failure can be inferred from those job statuses alone.
