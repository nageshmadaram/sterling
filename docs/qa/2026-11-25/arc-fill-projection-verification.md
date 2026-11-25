# Arc fill projection and reservation verification

25 November 2026. Audit-only E2/E3 partial evidence, related existing ARC-RCA-012/017/018/033/041/056, no new defect ID. Candidate #833 pinned 861c05c1fcdf63112bfc9facca635c5bb11a5e6e, journal blob 69af7c263af4c555e16d254ec1241e5c99bf709e.

## Executed evidence
Actual local Python 3.13.5 command: python /mnt/data/arc-projection-audit/probe.py. Seven source fragments verified LF-joined character count/FNV-1a: _transaction L62–71 329/88e648d0, helpers L73–97 816/2318e7e7, key L135–144 620/c134d1f9, reserve/claim L186–250 3708/a2cc8ed4, order identity check L252–263 569/79bdba20, mark_projected L383–391 510/fd701d9d, _observe_order L409–481 4422/8de2ff4a. Initial source fingerprint mismatch from two extra indentation spaces corrected and all fingerprints verified before successful run. Temporary disk SQLite, reduced intent/observation schema; stubbed readiness, mode admission, row conversion and DB adapter, synthetic Observation class matching required fields. Sequential controlled calls, no live broker or full app import. Harness SHA256 f2c54effb025c5361d090d8f2aabcd77be230ceff6b2f0cbb5153eb9de4670f9; stdout SHA256 3d32736a8d8980467d41f2d401ce21c56f3b4acb9f78d8808a1de74531609a57.

12 comparisons, 12 expected outcomes (10 protection checks, 2 scope diagnostics).
| Check | Observed |
|---|---|
| Partial fill of 4 units at 6 on order of 10 | PARTIAL, delta qty 4/value 24, pending projection |
| Duplicate cumulative observation | duplicate, version unchanged |
| Older cumulative observation of 2 | ignored, cumulative 4 retained |
| Second reservation 60 against 100 while partial reserve 60 | refused |
| Complete observation 10 | delta qty 6/value 36, version 2, pending |
| Ack stale version 1 | false |
| Ack version 2 twice | true then false |
| FILLED with projection pending, second reservation | accepted; scope diagnostic |
| CANCELLED with four fills and projection pending, second reservation | accepted; scope diagnostic |
| COMPLETE with only 4 of 10 | quarantine, reservation retained |
| OPEN overfilled 11 of 10 | quarantine |
| Same cumulative qty with corrected price | quarantine |

Synthetic units/currency, no claim of signed fill-ledger or inventory projection, crash recovery, exchange fill or actual canonical before-send execution. New reservation tests intentionally reuse constant available-capital evidence to isolate journal scope; real broker funds may change.

## Reservation-to-inventory boundary
[Journal reserve L186–240](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/order_journal.py#L186-L240) counts unresolved state or reconciliation_required=1, not projection_pending. [Observation L409–481](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/order_journal.py#L409-L481) writes terminal state and projection_pending in same transaction. Shared-risk pending reservation query similarly uses unresolved/reconciliation flags, not pending projection; actual combined guard not executed in this batch. [Live safety L542–584](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/live_safety.py#L542-L584) blocks SUBMITTING/UNKNOWN or reconciliation-required unresolved items, not terminal pending projection explicitly in inspected branch. [Execution service startup reconciliation L1503–1535](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L1503-L1535) explicitly checks pending projections. Other external exposure, strategy-specific protection, account and capital controls remain; actual ordering and reachability unknown. No actual live-order bypass established. Preserve journal idempotency and version CAS. Require exact isolated runtime interleaving tests for terminal observation, signed fill ledger, inventory projection, acknowledgement, new entry admission and recovery; ensure no undercount/double count or stale evidence during this interval. Do not weaken legitimate reductions.

Prior 384 reported distinct comparisons (225 pass/159 fail or mismatch) not rerun; add 12 expected outcomes -> 396 cumulative reported (237 pass/159 fail or mismatch). 60 supplementary investigations, 61 canonical records, 0 verified closures, 0/10 gates, 0/6 packages fully verified. Earlier checkout/CI/cloud blockers not retested. No application, production, broker, risk control or deployment changes.
