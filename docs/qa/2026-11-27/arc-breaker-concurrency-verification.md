# Arc breaker concurrent persistence verification — 27 November 2026 IST

PR #867, related #383. Source commit c671e679f9879bef81264f5e5717348f7a1ce6ff, state.py blob 7a8f3436678ec76c86857a212c52c2ae66a49b6f. Read-back alone cannot prevent overwriting a newer peak or HALT with a stale writer's value. The new conditional update uses BEGIN IMMEDIATE and exact prior bytes; the caller receives a typed storage failure if the record has changed. The process-local RLock serializes assessment and reset against one another. The operator diagnostic now reports missing previously cached storage as unknown.

## Executed component checks

Actual local command: python /tmp/sterling-cas-qa/probe.py. Python 3.13.5, SQLite 3.46.1, temporary on-disk SQLite database with reduced system_config schema, adapter with commit/rollback, injected read-back failures, two independent forked worker processes synchronized by a barrier. The actual _compare_and_set_breaker and _persist_breaker fragment was reconstructed from the pinned source and matched remote length 1610 / FNV-1a 63433469. Breaker object and DB adapter are fixture substitutes. Harness SHA256 6f66f69b5687d47f3c0a691773686e503c90000e8a73c4b548b04ce2edda9494; stdout SHA256 0d9c7dd47badc168466d5d5687437ef1fcc0a4e35ab3dd1c5691505dbfa1bcf6.

```
Source fragment verified: length=1610 FNV-1a=63433469
PASS initial insert
PASS stale initial writer preserves HALT
PASS matching update
PASS stale update preserves HALT
PASS concurrent deletion cannot recreate record
PASS unavailable DB refusal
PASS two independent writers, empty record
PASS two independent writers, existing record
PASS verified persistence
PASS read-back raise rejected
PASS read-back missing rejected
PASS read-back stale rejected
PASS persistence conflict converted to typed error
13/13 passed; Python 3.13.5, SQLite 3.46.1
```

In each independent-process race both workers used the same expected bytes and distinct payloads. Exactly one succeeded, exactly one was refused, and persisted bytes matched the winning payload. The stale writer could not overwrite a competing HALT. This proves the extracted write boundary, not full cross-process order admission atomicity. The real app DB adapter, cache locking, actual halt execution, administrative endpoint and protective exits still require integrated testing. Four additional application regression parameter cases were authored but not executed; previous fault-injection mocks were moved to the conditional-write seam and the admin reset read-back fault now occurs after the write.

No live orders, host changes, release, formal dossier closure or economic acceptance. CI infrastructure still requires independent recovery. Do not count these 13 checks as 13 canonical criteria.
