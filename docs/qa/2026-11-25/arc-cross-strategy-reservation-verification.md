# Arc cross-strategy durable reservation verification

25 November 2026. Audit-only positive component verification; no new CV ID or canonical defect. E2/E3 evidence, related ARC-RCA-012/033/056/041. Candidate #833 pinned 861c05c1fcdf63112bfc9facca635c5bb11a5e6e; order_journal.py blob 69af7c263af4c555e16d254ec1241e5c99bf709e.

## Executed evidence

Actual command python /mnt/data/arc-reservation-audit/probe.py. Python 3.13.5, temporary on-disk SQLite, independent processes using fork, barrier before each concurrent call, separate connections, transaction commit/rollback and cleanup. Original source fragments verified LF-joined length/FNV-1a: L62–71 329/88e648d0 (_transaction), L73–97 816/2318e7e7 (validation helpers), L135–144 620/c134d1f9 (make_key), L186–250 3708/a2cc8ed4 (reserve and claim_submission). UNRESOLVED set copied. Stubbed mode admission, ready check, row conversion, get and connection adapter; reduced SQL schema. No app imports, actual runtime, actual broker, production DB or execution. Raw stdout shows winner identities; winner can vary. Harness SHA256 00a5b82c7f80ad5519ad200077be1f479fe38a8ead9b0c76914fc700d973c234; stdout d552e203ebc40b4b5669c1ccea472719eb0f997a582b15e5936f6530e60e39b6.

| Check | Actual | Result |
|---|---|---|
| Snapback/SuperTrend same account each reserve 60 against available 100 | One accepted, one insufficient_unreserved_capital, one row | PASS |
| Same reservations different accounts | Both accepted | PASS |
| Same account distinct user IDs | One accepted, one refused | PASS |
| Concurrent duplicate exact request | Same key returned, one row | PASS |
| Concurrent claim same key | True and False, state SUBMITTING | PASS |
| Quarantined RESERVED claim | False, state remains RESERVED | PASS |
| Known CANCELLED reservation | Second reservation accepted | PASS |
| CANCELLED with reconciliation_required=1 | Second reservation refused | PASS |
| Scope diagnostic: two requests margin 30 each, committed-value payload 60 each | Both reserved, aggregate margin 60, aggregate committed value 120 | PASS (expected journal-only behavior, not verified shared-cap safety) |

Eight positive protection checks and one scope diagnostic, 9 pass/0 fail under defined expectations. State changes for terminal/quarantine fixtures injected directly into isolated reduced DB, not evidence of full transition lifecycle. These are narrow component results, not full application regression or verified closure.

## Remaining shared cap integration evidence

[Journal reserve](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/order_journal.py#L186-L250) atomically reserves capital_required across account_id (not uid), including unresolved or reconciliation-required rows. Shared-risk allocation independently uses max(capital_required, committed notional) and account+uid inventory/reservations. [Shared risk](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py#L181-L280) is a separate guard, not part of the executed transaction. [Execution service](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L765-L820) checks shared risk before reserve, records committed value in payload. [Final before-send checks](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L985-L1041) recheck shared risk ignoring own reservation and other admission state. [Identity lock](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_identity_lock.py) is process/loop-local and uid-scoped. Do not infer shared allocation bypass from the journal-only diagnostic: final guard may refuse both or one, and other guards may block either request. Actual integrated interleavings, reservation-to-fill inventory projection, freshness of capital, account/user semantics and cross-process shared allocation remain unknown.

Required integrated acceptance: preserve durable journal transaction and claim CAS; use same account, multiple active strategies, distinct isolated workers, controlled simulated margin/notional and exposure cap. Force interleavings before reserve, claim, final-send and fill projection. Assert total admitted commitments never exceed the declared cap; reconcile reservations and terminal states without loss or double counting; verify actual account binding and the intended owner/physical-account scope. No external broker traffic, no live exposure, no policy weakening.

## Reconciliation

Prior 364 distinct reported comparisons (205 pass/159 fail or mismatch) not rerun. Add 9 (8 protection checks and 1 scope diagnostic, all expected behavior) -> 373 cumulative reported (214 pass/159 fail or mismatch). 60 supplementary investigations, 61 canonical records, 0 verified closures and 0/10 fully verified gates unchanged. E2/E3 receive positive partial evidence only, 0/6 complete packages. Earlier 89 unreproduced checks and previous checkout/CI/cloud blockers not retested. No application or production changes.
