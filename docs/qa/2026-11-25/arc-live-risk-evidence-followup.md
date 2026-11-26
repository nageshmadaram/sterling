# Arc active risk evidence validation — CV-59/60

2026-11-25. Audit only. Candidate #833 immutable head 861c05c1fcdf63112bfc9facca635c5bb11a5e6e. Main baseline b535eca9bbcfc840f6f421404b0b447d9b925552. No code, test code, broker or risk-policy mutations.

## Executed evidence

Actual Python 3.13.5 command: python /mnt/data/arc-live-risk-audit/probe.py. Original two source fragments from backend/app/services/live_minimum_gate.py blob 7ff649056e8aa9c4f4e63f72d7872e70187ca746 verified before execution against retrieved LF-joined length/FNV-1a: L89–111 822/82f7f584, L181–226 2068/c425d2e4. Async mock broker and namespace requests; isolated in-memory SQLite with reduced schema matching the relevant column declarations. No app imports, actual broker, operator database or live order. Harness SHA256 0ab76e886dbde16d39b170acafe820897357db3794bae18ef699daca4e39782a; output SHA256 b513ced0df6ddebd2677b12010865f4e3fb835ad0180d46f02c6ba5c0263f0f4. 24 comparisons: 13 pass, 11 fail under proposed strict evidence validation contract. Counts are boundary checks, not 11 independent bugs.

## CV-59 — malformed inventory interpreted as zero or understated exposure (proposed conditional P0; ARC-RCA-012/033/056/041, related CV-23)

[Source L89–111](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/live_minimum_gate.py#L89-L111). int(row.get("net_quantity") or 0) coerces values; reconciliation flag checked only after zero-quantity skip.

13 checks: None, empty list, valid long/short (10*100+5*200=2000), ordinary flat row, held flagged row, held zero cost, nonnumeric quantity (7 pass). Fractional 0.9 returns zero, fractional 10.9 returns 1000 at cost 100, Boolean True returns 100, flagged zero returns zero, missing quantity returns zero, SQLite fractional row returns zero (6 fail against strict proposed unknown/refusal contract). Flagged-zero treatment requires explicit semantic policy; other reconciliation authorities may already block it.

[DB schema L322–337](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/db.py#L322-L337) defines non-STRICT INTEGER net_quantity, REAL average_cost, INTEGER reconciliation_required with no relevant CHECK constraints in inspected declaration. [Strict reader L1655–1668](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/db.py#L1655-L1668) returns dict rows and handles DB read failure, but does not itself validate numeric domains. Blob 1b931a2b24db34808c383d232a699e32632169be. In isolated reduced SQLite schema INSERT 0.9 returned Python float 0.9 despite INTEGER affinity, then exposure function returned 0.0. This establishes that column affinity is not validation, NOT that malformed records occur through actual Sterling writers; set_inventory explicitly converts quantity to int, other writers and migrations require full review.

## CV-60 — lot-size evidence coercion/absence conflation (proposed conditional P0; ARC-RCA-002/033/050/056/041)

[Source L181–226](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/live_minimum_gate.py#L181-L226). _positive_int converts fractional and Boolean quantities; malformed evidence is indistinguishable from absent evidence. 11 checks: all agree, broker only, disagreement, unknown broker, consistent evidence without broker lookup, no evidence (6 pass). Fractional broker 65.9/declared 65 ->65; fractional payload 65.9/broker65 ->65; broker True ->1; payload True without lookup ->1; malformed payload "bad" with held/broker65 ->65 (5 fail). No assertion of actual broker data corruption or order submission. Broker adapter may normalize before lookup and canonical request may constrain quantity.

## Downstream controls and acceptance

[evaluate_entry L266–308](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/live_minimum_gate.py#L266-L308) calls gross reader and lot resolver when max_lots configured. Shared risk also calls gross reader for allocation caps. [Pure check_order L286–317](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/core/live_minimum.py#L286-L317) rejects unknown/nonfinite gross, insufficient lot evidence and mismatched quantity/lot cap, but finite zero and coerced positive integer values need separate provenance validation. Other SafetySupervisor, recovery, broker instrument validation, journal and transport controls remain in place. Integrated reachability and ability to affect actual orders UNKNOWN; no actual unsafe order claim.

Require typed exact whole signed inventory quantities and positive whole lot sizes, explicit field presence, separate absent/malformed/contradictory states, finite positive cost for held positions, reconcile flagged rows under explicit policy, validate at writers/readers and broker normalization boundary, then test actual isolated database migrations and all active strategy gates. Preserve legitimate reductions and existing fail-closed entry controls. Do not mutate live state.

## Reconciliation

Previous 340 cumulative reported comparisons (192 pass/148 fail or mismatch) not rerun; 24 new (13 pass/11 fail) -> 364 cumulative reported (205 pass/159 fail or mismatch). 60 supplemental subcases mapped to unchanged 61 canonical records. Zero verified closures, 0/10 fully verified readiness gates. Full integration, runtime, actual market data, genuine Arc To-do readback and economic validation remain unverified. Previous CI/DNS/empty cloud wallet blockers not retested in this continuation. No new independent defect-count inflation or production change.
