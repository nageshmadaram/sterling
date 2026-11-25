# Arc session and strategy-version consistency follow-up — CV-30/31

2026-11-25. Audit only. Candidate #831 pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, unified_engine.py blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. [Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py). Schema explicitly describes cutoff hour/minute as IST. Existing #829 draft and 61 canonical records preserved.

## CV-30 — timezone representation changes session decisions (proposed P0 subcase, ARC-RCA-020/015)

Source L464 parses timestamp with pd.to_datetime without converting to exchange timezone; L661–668 compares raw hour/minute against session cutoff; L731–739 uses raw hour/minute for entry block. _bar_date L277–286 does convert aware timestamps to Asia/Kolkata for date calculation, but that does not normalize dt for other uses.

Executed local python /mnt/data/arc-audit-1125-session/probe.py (pandas 2.2.3). Exact copied fragments checked via character count/FNV-1a: parse 50/47e2611c, cutoff 450/ea3e9030, admission 403/8889dcc8. Test evaluates exit and flat entry predicates separately using stub context, not integrated trade lifecycle. Same instant encoded in UTC or Asia/Kolkata, both LONG/SHORT; fixture cutoff 14:45 and existing entry predicate 13:45; not claimed production policy. Bar close 100, slippage 1. Expected identical decisions for equivalent timezone-aware timestamps.

| IST time | Expected exit / block fresh signal | IST observed | UTC observed | Comparisons |
|---|---|---|---|---|
| 13:44 | no/no | no/no | no/no | 4 pass |
| 13:45 | no/yes | no/yes | no/no | 2 pass 2 fail |
| 14:44 | no/yes | no/yes | no/no | 2 pass 2 fail |
| 14:45 | yes/yes | yes/yes (99 long/101 short) | no/no | 2 pass 2 fail |

16 comparisons: 10 pass, 6 fail. Harness SHA256 155144a43c6b0132640109aad9e204785b10fec21f66d873b33220e3b832776c; stdout SHA256 e2f03f4814c719e86d72530fe5d3b8e2a7ea63e23949451b8c5d32925213a0e4. No real market replay or actual order. Provider may normalize timestamps upstream; reachability must be established for every accepted provider/entry point. Source-only adjacent concern: pending entry at L516–524 fills next supplied bar without explicit session identity/deadline check in that fragment; investigate missing bars, next-session fill, expiry, holidays, and open/close label conventions. Same-bar signal reversal L670–678 uses signal bar close; validate causal execution availability and timestamps, not a newly reproduced finding. 

Acceptance: authoritative exchange timezone and calendar, timezone-aware canonical timestamps and separate open/close/observed-at semantics, reject ambiguous naive timestamps or require explicit provenance; equivalent instant decisions invariant across representations; session limits evaluated again at actual executable entry, scheduled exit at causal available price, maintain lawful reduction. Test all supported intervals, provider timezone encodings, cutoff edges, missing bars, overnight policy and both directions. No assertion of financial loss or live exposure.

## CV-31 — inconsistent strategy version resolution (proposed P1 subcase, ARC-RCA-007/024/059)

L183 signal version accepts strategy_version or version alias or default; L500 exit-management flag only compares strategy_version with default, and uses different treatment of falsey and unknown values. V2 features guarded by is_ae_v2 include scaling, breakeven ratchet in the scaling branch and stagnation exit. General dynamic trailing remains separate. Schema strategy_params is Dict[str, Any]; actual upstream constraints and end-to-end reachability unknown.

Executed local python /mnt/data/arc-audit-1125-session/version_probe.py; exact expressions match 106/dd309fa8 and 136/d17a1dcc. Compare V2 signal branch (version != v1_baseline) to V2 exit flag in eight configurations; no price simulation.
| Configuration | Signal | V2 exit flag | Result |
|---|---|---|---|
| {} | V2 | true | PASS |
| strategy_version=v1_baseline | V1 | false | PASS |
| strategy_version=v2_hardened | V2 | true | PASS |
| version=v1_baseline | V1 | true | FAIL |
| version=v2_hardened | V2 | true | PASS |
| strategy_version=None | V2 | false | FAIL |
| strategy_version=empty | V2 | false | FAIL |
| strategy_version=v3_unknown | V2 | false | FAIL |

8 comparisons: 4 pass, 4 fail. Harness SHA256 4fb79dab18c8d3d18d2fc73f76eeffcdac8b3a64952b7fe106ea158d6f660c03; stdout SHA256 0c5233bda9312f02e92c01acb3e8c5769a85ca99be38a936f99e13ab416b7795. Require a single validated, immutable effective strategy version for signal, execution, parameters, result metadata, comparison and provenance; explicitly define compatibility aliases, conflicts, missing/null/unknown policy; reject unsupported versions; integrated tests must verify actual exits and costs under both versions, not only flags. No evidence of magnitude of economic effect.

## Cumulative and scope

New actual comparisons 24 (14 pass, 10 fail). Prior 105 reported comparisons (60 pass,45 fail/mismatch) not rerun; 129 cumulative reported (74 pass,55 fail/mismatch), not application regression or independent defect count. 31 supplemental CV subcases mapped to existing canonical families; 61 canonical records unchanged. No readiness gate closed. Full exact checkout regression, authenticated runtime/Arc To-do, corrected genuine historical replay, economic results and independent verification remain unverified. Prior DNS and CI evidence retained, not re-tested in this batch. No application, production risk, broker or deployment changes.
