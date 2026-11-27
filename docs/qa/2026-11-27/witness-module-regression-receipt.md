# Exact-blob standalone witness regression receipt — 2026-11-27

## Scope and identity

Source revision: `9445d97bc645607ce0cc306c765361423e8cbe7d` (main at inspection). Complete source and test files were copied from GitHub and independently checked with Git blob hashes before executing pytest. No source fragments or substitute witness implementations were used. Empty package initializers isolated these standalone modules from application startup and repository conftest.

| Repository path | Verified Git blob |
| --- | --- |
| backend/app/services/storage_fault_witness.py | 131e3531258e35c1840182c6ab245c7a1d7224ba |
| backend/app/services/kite_engine/drawdown_witness.py | 43e074a8bc7de6570f5acf3f1a1a21034c7988fb |
| backend/tests/unit/test_storage_fault_witness.py | 18728e7f557f4fb3e0416692cfb049a20925106e |
| backend/tests/services/test_drawdown_witness.py | c6249628cdb5fb8ec4fefb1ced3fae099af268eb |

Environment: isolated Linux x86_64, Python 3.13.5, pytest 9.0.2, SQLite 3.46.1.

## Executed results

- Storage-fault witness: 16 passed in 1.17s.
- Drawdown witness: 37 passed in 0.58s.
- Combined repeat: 53 passed in 2.21s, exit 0.
- Low-storage runner: bash syntax passed; execution against a temporary synthetic Git repository containing the same four byte-identical Git blobs produced 53 passed in 1.81s, exit 0. No claim that this synthetic fixture commit is the remote main revision.

Combined direct execution output:

```
.....................................................                    [100%]
53 passed in 2.21s
```

## Reproduction

Run `bash docs/qa/2026-11-27/verify_witness_modules.sh REPO_ROOT FULL_COMMIT_SHA ABSOLUTE_PYTHON` using an existing interpreter with pytest installed. The runner extracts four files from the pinned commit, validates their Git blob hashes, isolates environment and package initialization, and saves exit status, logs and SHA-256 checksums in a private temporary directory. It neither fetches nor modifies the production checkout, deploys services, nor copies frontend dependencies.

## Acceptance limitations

This is complete coverage of the two named standalone test files, not a full application regression. The application-level database recovery, SAFE_MODE, drawdown state authority fencing, API and frontend integration tests have not been certified here. Host storage provisioning, physical mount authenticity, full database rollback protection, actual broker reconciliation, release deployment and live-trading authorization remain separate. Issue #383 and the go-live hold remain open.
