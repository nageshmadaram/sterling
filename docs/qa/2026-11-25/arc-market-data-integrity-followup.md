# Arc market data integrity follow-up — CV-34/35/36

2026-11-25. Documentation only. Candidate #831 engine pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. Candidate #830 API pinned 5ffff987fc56800630b7bdcfaf061f6c912d8709, blob 27e51a5082e845ff3fb13343627576d5ec149d6e. [Engine source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L436-L474), [API source](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py#L276-L340). Candidates are separate; no merged combined-runtime claim.

## Actual executed evidence
Ran python /mnt/data/arc-audit-1125-input/probe.py, pandas 2.2.3. Verified exact LF-joined source fragments by length/FNV-1a: engine L436–474 1640/186ee7d6; API L276–303 1552/82f50e97. Engine wrapper returns preprocessed dataframe before actual strategy execution; API wrapper uses same validator with stub HTTPException, fixture provider label, no network. Harness SHA256 c134b1cf3d7dfc925def36cce89e412377a7c55b5fe8d8a5d2e92cfb2ae661d1; stdout SHA256 e2325811750eedb140a859857a8d8346ee1b14e153d87483f3cfa1ddae32270c. 20 synthetic fixture rows, 5m IST-aware timestamps 24 Nov 2026 09:15 onwards, OHLC 100/102/98/101 volume 100. Each mutation tested independently against both extracted boundaries. Expectations represent strict research admission, not all currently authorized behavior. Gap refusal is conditional on required coverage, not universal rejection of legitimate sparse data; incomplete flag is hypothetical unless provider contract establishes it.

| Fixture | Expected | Engine | API |
|---|---|---|---|
| Valid | accept | pass | pass |
| Numeric string close | accept | pass | pass |
| UTC equivalent | accept | pass | pass |
| bad close | reject | fail (NaN) | pass |
| NaN close | reject | fail | pass |
| infinity close | reject | fail | pass |
| zero close | reject | fail | pass |
| negative low | reject | fail | pass |
| inverted high | reject | fail | pass |
| one missing close | reject | fail (NaN) | pass |
| missing close column | reject | pass | pass |
| missing volume column | reject | fail (1000.0) | pass |
| bad volume | reject | fail (0.0) | pass |
| negative volume | reject | fail | pass |
| duplicate timestamp | reject | fail | pass |
| unordered timestamps | reject | fail (sorts) | pass |
| missing timestamp column | reject | fail (inferred timestamps) | pass |
| one missing timestamp | reject | fail | pass |
| Boolean low | reject | fail | fail (1.0) |
| Boolean volume | reject | fail | fail (1.0) |
| date-only timestamps in 5m history | reject | fail | fail (midnight) |
| 30m additional gap | reject under contiguous fixture policy | fail | fail |
| explicit complete=False | reject under proposed flag contract | fail | fail |

23 fixtures x 2 boundaries = 46 comparisons, 22 pass,24 fail. Engine 4 pass/19 fail; API 18 pass/5 fail. Sorting unordered history could be valid with explicit contract and duplicate resolution; strict test not universal production bug. No full module import, broker or market data.

## CV-34 — engine input contract inconsistency (proposed P0 subcase ARC-RCA-001/019/020)
Direct engine preamble accepts malformed/nonfinite/missing individual OHLC, negative/invalid volume, duplicates, missing timestamps, and invents volume/timestamps. Candidate #830 API prevents many of these inputs in inspected path (20-row loader and validation before engine invocation). Full call graph including non-API consumers unknown. Do not claim bypass in that API or actual incorrect market P&L. Require shared versioned candle validation for real-history paths, explicit synthetic research/demo boundary, finite positive prices, coherent OHLC, appropriate volume semantics, timestamp provenance, deterministic ordering and uniqueness, typed refusals. Test all entry points and integrated candidates.

## CV-35 — residual API validation contract (proposed P1, conditional P0 implications; ARC-RCA-002/019/020)
API converts booleans to 1.0 via float; accepts date-only 5m timestamps and gaps; no explicit completion-flag handling in extracted fragment. Require provider-specific schema, candle interval/coverage/calendar, observed-at/complete-bar contract, explicit no-trade vs missing observation distinctions, and refusal or documented uncertainty. No evidence the actual provider sends those invalid inputs; explicit incomplete flag fixture is proposed, not a known provider field. No unconditional rejection of legitimate exchange-session gaps. CV-30 qualification: #830 normalizes timestamp to Asia/Kolkata in L288–291 before returning rows to unified endpoint. This mitigates the prior UTC/IST mismatch in that candidate path. Engine fragment still differs and combined runtime unverified. Earlier CV-32 duplicate case also mitigated by API duplicate rejection; gap/session expiry remains unresolved.

## CV-36 — funding predicate lacks finite/domain checks (proposed P0 subcase ARC-RCA-033/056)
Ran python /mnt/data/arc-audit-1125-input/funding_probe.py. L532–536 exact fragment length/FNV-1a 250/6f78daf5; only predicate executed via dedent/exec, no fee, request or pricing calls. SHA256 harness ed0e79262a396831209c158630251d09192a0de27ba0975f1c1f6124555e9c17; stdout 85624a8833cb0dcbda36c5029b02d573bb46e85ebef51df3b0244dbee4b60730. Base capital=1000 basis=100 qty=1 fee=1 entry=100. Individual mutations: capital 50, qty 0, entry 0, basis inf all correctly reject; base correctly admits. NaN entry and basis, NaN capital, NaN fee, basis -100 and fee -1 all admit despite strict finite/domain expectation. 5 pass/5 fail. Negative fee rejection assumes no rebates in this model; legitimate rebates require explicit contract. Upstream may reject malformed values, full reachability unknown. Require finite/domain admission and typed invalid evidence separate from inadequate capital; test actual pricing/fee/schema paths and mark-to-market capital including invalid quantities. No live trade or economic loss claim.

## Scope and totals
56 new comparisons (27 pass,29 fail). Prior 147 reported comparisons (82 pass,65 fail/mismatch) not rerun; cumulative 203 reported (109 pass,94 fail/mismatch). Different scopes; not overall app test rate or count of independently confirmed bugs. 36 supplemental CV subcases mapped to 61 canonical records, no closure. Existing candidate and production code untouched. Integrated regression, broker/runtime, genuine historical replay and Arc To-do persistence unverified; prior DNS/CI blockers not retested. No G0–G9 gate fully verified.
