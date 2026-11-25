# Arc shared allocation guard verification

2026-11-25. Audit-only positive partial E2/E3 evidence, related existing ARC-RCA-012/033/041/056 and prior cross-strategy reservation verification. No new canonical defect or CV ID. Candidate #833 pinned 861c05c1fcdf63112bfc9facca635c5bb11a5e6e.

## Executed evidence

Actual local command python /mnt/data/arc-shared-guard-audit/probe.py. Harness SHA256 4a5993ced51ec25f491bf50a36b3001f9603ebac9d6a849d62c6d99decb60d5f; stdout SHA256 59c0a87de9baab5fdce858fcc051492c5b85889b6597f5e3f431181f036920b3. Original shared_risk.py blob 458f774d730bf7eb50ba23ab0d8c452e341cb643 L169–260 length/FNV-1a 4202/f520a320 verified against fresh read; actual committed_value and entry_refusal functions executed. Reused exact source-matched order_journal fragments from prior harness (L62–71 329/88e648d0, L73–97 816/2318e7e7, L135–144 620/c134d1f9, L186–250 3708/a2cc8ed4, blob 69af7c263af4c555e16d254ec1241e5c99bf709e), verified before execution. Separate forked processes, two synchronization barriers, temporary disk SQLite and reduced schema, explicit config selection, inventory, loss, replay/hedge, readiness, mode admission and row/DB adapter stubs. No application import or actual broker, live orders, actual config or production database. Worker performs initial shared check, barrier, actual journal reserve, second barrier, shared check excluding own intent; claim_submission is defined but not invoked in new tests. RESERVED rows count as unresolved, as do SUBMITTING rows; actual canonical before_send callback and transition path not executed.

## Results

11 comparisons, 11 expected outcomes (10 protection checks and 1 scope diagnostic), zero unexpected. Synthetic cap 100, margin 30 per request, quantity 1, price 60 unless noted. For concurrent cases prechecks both finish before either reserve, both reservations finish before final checks. No real financial amounts.

| Case | Observed |
|---|---|
| Same uid/account, combined committed 120 | Both prechecks pass, both reserve; both final guards refuse |
| Same uid/account, combined committed 100 | Both final guards accept |
| Own reservation exclusion | Own excluded: accepts; without exclusion: refuses |
| Later strategy with existing commitment 60 | Refused |
| CANCELLED, no reconciliation flag | Accepted |
| CANCELLED, reconciliation_required=1 | Refused |
| Legacy FUT reservation missing committed notional | Refused with explicit unreadable reason |
| Existing gross 41, new amount 60 | Refused |
| Existing gross 40, new amount 60 | Accepted |
| Unknown gross exposure | Refused |
| Distinct uid, same account, combined committed 120 | Both final guards accept; scope diagnostic |

Terminal/flag states injected into reduced DB, not an integrated cancellation workflow. No assertion that both simultaneous refusals indicate an unsafe outcome; possible availability/cleanup tradeoff needs real transition evidence.

## Scope and follow-up

[Shared guard L169–260](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py#L169-L260) filters uid AND account_id, whereas [journal L186–240](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/order_journal.py#L186-L240) sums pending capital_required by account_id alone. This is a proven distinction in scope, not a demonstrated authorization bypass. Distinct users sharing an account ID could be impossible under actual account binding or intentionally separate per-owner allocations; unknown. User-scoped config and account-scope physical broker balance semantics must be explicitly reconciled. No policy change recommended without evidence. [Execution service final guard L985–1041](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py#L985-L1041) calls shared guard and other checks; not executed. Need actual isolated runtime, binding enforcement, separate workers, claim/submit/cancel/reject, fill projection interleavings, fresh margin, and atomic consistency between reservations and inventory. Check liveness and cancellation of mutually blocked reservations, retry safety, and preservation of protective reductions. Maintain existing safeguards.

## Reconciliation

Prior 373 reported distinct targeted comparisons (214 pass/159 fail or mismatch) not rerun; add 11 expected outcomes (10 guard checks, 1 scope diagnostic) -> 384 cumulative reported (225 pass/159 fail or mismatch). 60 supplemental investigations, 61 canonical records, 0 verified closures, 0/10 fully verified gates and 0/6 complete packages unchanged. Prior checkout DNS, CI and cloud wallet blockers not retested. No application code, broker, risk policy, production or deployment changes. Counts do not measure complete application coverage or profitability.
