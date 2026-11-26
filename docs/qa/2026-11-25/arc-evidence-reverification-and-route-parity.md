# Arc evidence reverification and route parity — CV-48

2026-11-25. Audit-only. Main b535eca9bbcfc840f6f421404b0b447d9b925552; PR #829 open draft prior head c9d1f571cba45e2cb3150fed8dee52cf66ba4355. Candidate heads #830 5ffff987fc56800630b7bdcfaf061f6c912d8709 (3 paths), #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219 (11 paths), #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e (16 paths), each open draft on same main, verified by PR readback. No implementation, merge, deployment, broker, risk or production action.

## Reverification of existing local evidence

Executed all ten available Python harnesses from conversation attachments in current container, NumPy 2.3.5 / pandas 2.2.3. Each exited 0 (harness execution status, not all tests passing). Stdout saved separately in /mnt/data/arc-final-recheck; previous logs untouched. Each harness's embedded source match assertions passed. Reproduced recorded aggregate outcomes; not a full repository test suite, independent reviewer approval or new unique cases.

| Harness | Pass | Fail |
|---|---:|---:|
| arc-audit-1125/probe.py | 10 | 6 |
| arc-audit-1125-session/probe.py | 10 | 6 |
| arc-audit-1125-session/version_probe.py | 4 | 4 |
| arc-audit-1125-chronology/probe.py | 8 | 10 |
| arc-audit-1125-input/probe.py | 22 | 24 |
| arc-audit-1125-input/funding_probe.py | 5 | 5 |
| arc-audit-1125-option/probe.py | 14 | 6 |
| arc-metrics-audit/probe.py | 9 | 6 |
| arc-lot-cost-audit/probe.py | 17 | 3 |
| arc-comparison-audit/probe.py | 7 | 3 |
| Total (rerun, NOT added to cumulative unique comparisons) | 106 | 73 |

These account for 179 of the previous 268 reported comparisons; earlier 89 (50 pass/39 fail or mismatch) not rerun. Failure counts include controlled proposed strict acceptance semantics and model limitations; not independently confirmed distinct bugs.

## CV-48 — comparative endpoint omits lot-size master (proposed P0 research integrity; ARC-RCA-002/003/013/024/056)

[Unified endpoint #830 L330–341](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py#L330-L341) normalizes symbol, loads master if no override, passes master_lot_sizes. [Comparison endpoint #830 L401–418](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py#L401-L418) loads history but passes original body and no master. [Comparison function #831 L1029–1075](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L1029-L1075) invokes unified engine for both versions without master. Exact source blobs: API 27e51a5082e845ff3fb13343627576d5ec149d6e; engine aa6a6ef7816d0ebfb5557e20af911307d37229a2; lot resolver 0d7c3c7d6d48d50ebcab37e326a0a74eee913f73.

Actual new test /mnt/data/arc-final-recheck/lot_parity_probe.py extracts the literal LOT and AB source from previously saved harnesses and verifies LF-joined count/FNV-1a LOT L26–143 4789/ad7944d3, AB L1029–1075 2381/86d2a328 against previously retrieved immutable source. First execution stopped at missing terminal LF hash mismatch; corrected and reran with pipefail. Exact resolver and comparison function execute; stub replay delegates to actual resolver and returns minimal synthetic metrics, no API import/network or full engine. Unified direct stub mirrors endpoint's master argument. Fixture quantities are hypothetical, not official historical exchange data. SHA256 harness 49b3000dcf39e66a465b783d1a69f65ad0afa883543de2627ccd05e4261fb924; stdout 8d4219a77946ddfaba11bc6c938992c06b962f60c4f472d460b1390418b036de.

| Fixture | Unified | Compare V1/V2 | Result |
|---|---|---|---|
| SBIN 2026-01-05 master 750 | 750 | refused | FAIL |
| NIFTY 2026-01-05 master 75 | 75 | 65/65 | FAIL |
| NIFTY 2025-01-05 master 65 | 75 | 75/75 | PASS |
| SBIN override 50 | 50 | 50/50 | PASS |
| Unknown no master | refused | refused | PASS |
| NIFTY no master | 65 | 65/65 | PASS |

6 new comparisons, 4 pass/2 fail. Actual historical contract applicability, UI/combined endpoint reachability and economic magnitude unverified. Same provider data and comparison inputs do not establish identical execution specifications. Require shared normalized request, immutable as-of instrument metadata, explicit lot overrides and provenance for both endpoints; enforce CV-43/44 historical identity concerns, not merely propagate an unqualified current master. Compare direct run and each A/B arm using genuine same instrument and data, verify quantity, funding, fee, marked and realized P&L parity. Test typed unavailable-data errors.

## Scope and remaining evidence

#830 [loader L179–183](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py#L179-L183) explicitly rejects multi-instrument requests and scan_all_stocks rather than implementing a shared portfolio ledger. Positive fail-closed source evidence for ARC-RCA-003; not an integrated execution test or missing portfolio implementation closure. Cross-strategy allocation at actual live/paper account level requires authenticated, isolated runtime ledger and simultaneous reservations; do not infer from single-instrument research results.

Exact checkout reattempt in current container: timeout 8 git ls-remote https://github.com/nageshmadaram/sterling.git refs/heads/main returned 128 Could not resolve host github.com. GitHub connector can read source, but full exact checkout/CI artifacts/runtime/Arc To-do remain unverified; previous CI failure root cause remains unknown and was not retested. 61 canonical records retain 23 P0/26 P1/8 P2/4 P3; 48 supplementary subcases mapped to canonical families. 274 cumulative reported distinct targeted comparisons (160 pass/114 fail or mismatch), including 185 executed in this current recheck (110 pass/75 fail) and earliest 89 not rerun. No new independent defect count inflation, no verified closure, 0/10 readiness gates fully verified.

Actionable remaining evidence dependencies: exact combined candidate checkout + full tests (W0); authenticated paper-only lifecycle, account isolation, order/position/protection/recovery trace (W1); cross-strategy capital, margin and atomic reservation tests with controlled concurrency (W2); genuine historical instrument, provider coverage, time/fee and causal replay (W3); actual authoring/activation and configuration readback (W4); frozen OOS/forward economic evidence (W5). Actual Arc To-do ID remains pending reconciliation; do not create a third placeholder. No new production changes. Further implementation requires authorization outside attached audit-only scope. Static subcase discovery is not a finite progress denominator; remaining exact integrated proof is blocked, not a reason to repeat speculative defect counts.
