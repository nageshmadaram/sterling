# Arc performance statistics and transaction-cost follow-up — CV-39–42

2026-11-25. Audit only. Candidate #831 immutable head f8ef31de48c10d2f143691eeb96d9bb4c672e219, unified_engine.py blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. [Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L892-L1027).

## Executed evidence

Ran python /mnt/data/arc-metrics-audit/probe.py; output results.txt. Four exact LF-joined fragments matched remote character count/FNV-1a: L892–902 465/19880c6b; L944–948 387/f5525c45; L958–968 620/28e95fb4; L996–1027 1462/f7039d89. Actual pandas/NumPy; SimpleNamespace substitutes for result and trade objects; no full module import or actual market data. Harness SHA256 a85f8d553198ec2edafea6b916cd9f510534948c58ae0ce22ca29491c849bb14; stdout SHA256 d6523e5da3218c80b8a873693514835cf0a92884fb83a131a51d150165c336da. 15 comparisons, 9 pass, 6 fail. Proposed acceptance semantics below, not proof of violations of every current interface contract.

## CV-39 — undefined ratios substituted with numerical values (proposed P1; ARC-RCA-022)

PNL [20,-10] produces PF=2 payoff=2 (2 pass). [20,10] gives PF=99 and payoff=15 (2 fail against explicit undefined state). Scaling positive-only PNL 10x gives payoff=150, not scale invariant (1 fail). Profit factor can be unbounded where gains exist and losses zero; payoff is undefined without negative-loss observations. Neither arbitrary PF sentinel nor monetary average as dimensionless ratio is acceptable for automated rankings. Preserve typed reason, counts and sample size, avoid sentinel comparisons, verify all UI/export and strategy-ranking consumers. Current consumer reachability unknown.

## CV-40 — zero PNL combined with negative losses (proposed P1; ARC-RCA-022)

PNL [20,-10,0] gives losing_trades=2 and average loss=5 rather than 1 actual negative loss and magnitude=10 under proposed three-category convention (2 fail). Counting non-winners as losses may be intentional; if so label explicitly. Require distinct win/loss/breakeven counts, explicit win-rate denominator, correct average negative loss and documented streak semantics. No demonstrated economic impact.

## CV-41 — annualization fallback masks positive return (proposed P1; ARC-RCA-021/022)

Starting capital 100. Ending 110 after 365.25 days -> 10% CAGR (pass); ending 110 after 60s -> 0% (fail against typed unavailable annualization); flat after 60s -> 0% (pass); zero ending capital after 1 day -> -100% (pass). Existing code documents extreme annualization fallback, but numeric zero confounds actual flat and undefined extreme results. Require nullable/typed status, sample horizon, finite checks and explicit risk-ratio availability. No claim of typical replay duration or actual incident.

## Positive Monte Carlo verification (ARC-RCA-057)

Original _run_monte_carlo: five -10 losses from 100 -> p95 drawdown 50% (pass, prior issue had 44.44%); same mixed PNL gives identical repeat result (pass); five +10 -> mean 50% (pass); all -10 -> probability of positive resampled return 0% (pass). Four passes. IID resampling remains a conditional model, not calibrated probability of future profit; dependence, funding-aware path and genuine market validation not covered. No verified canonical closure.

## CV-42 — spot/futures fee conflation (source only, proposed P1; ARC-RCA-013/024/059)

Schema backend/app/schemas/backtest.py blob cc5e754def2e19f0c8ee7f80472aba1aef85397c L28–30 advertises spot. Engine _contract_model L368–382 returns same non-option representation for spot and futures; _order_charge L384–403 chooses NFO/BFO FUTURES segment and KIND_FUTURE for all non-options. Shared simulation/charges.py blob 99a57263e424a388fa3b8703b30c5e3f3c727b31 separately declares KIND_EQUITY. snapback_costs_v2.py blob 46daf1d4e968f7aea639132af6dd175b7dd169ef declares derivatives venue/segment rates. This establishes source mapping, not actual mischarged order or statutory rate accuracy. If spot refers to an underlying-only research proxy, make pricing/fee convention explicit and do not label as authoritative executable cash-market returns. If supported as cash-market replay, route correct instrument type, dated rate schedule, venue/product, fees and lot rules; otherwise reject unsupported instrument. No executed cost tests in this batch; full statutory rates require official dated verification and actual contract-note reconciliation. No fee calculation or policy changes.

## Reconciliation

Prior 223 reported comparisons (123 pass/100 fail or mismatch) not rerun; new 15 (9 pass/6 fail) -> 238 cumulative reported (132 pass/106 fail or mismatch), not full application regression. 42 supplemental CV subcases linked to unchanged 61 canonical records; CV-42 source-only. No closure or G0–G9 gate verified. Full combined integration, genuine historical replay, actual runtime/To-do, broker and independent approval unverified. Prior DNS/CI issues not retested. No executable application code, trading state, merge or deployment changes.
