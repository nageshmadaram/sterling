# Snapback direction and sizing experiment — 2026-12-07

Operator-reported SSH output, source commit 890af2b7af57cde49bdc74d46d9cfbf88f99e8b5, 25 tests passed in 0.57 s. Report path .runtime/cas-research-GuIsBd5F/admission-ZAdYhRhI/direction-comparison.json. Transcript truncated in ICICIBANK PE row; use the full local report for missing details. No independent retrieval or verification of that report here.

Scalp baseline 267 trades, INR 12697.25; challenger 235 trades, INR 8505.50. Ultra-scalp baseline 268 trades, INR 11336.50; challenger 236 trades, INR 6849.00. Do not sum modes. CE-only addition to previous scalp baseline is 152 trades, INR 5685.50; PE results match prior reported rows. CE and PE run with independent capital, not a shared risk budget. All 12 contracts have incomplete session coverage (138/216). No skips, errors or unresolved positions in reported aggregates.

Scalp per-contract INR: NIFTY CE 3491.50 vs 4465.25; NIFTY PE 854.75 vs -401.75; BANKNIFTY CE 2194.00 vs -1883.00; BANKNIFTY PE 6157.00 vs 6325.00. Extra per-unit round-trip points 0.5/1/2, summed across the four observed trading contracts only: baseline 5979.75/-737.75/-14172.75; challenger 2723.00/-3059.50/-14624.50. These are diagnostic cost shocks, not observed quotes. No global challenger promotion or post-hoc specialization.

Stock one-lot admission is blocked by stop-risk for all visible RELIANCE (500), HDFCBANK (650) and ICICIBANK (700) attempts, both directions. At initial INR 100000, 0.5% risk, 4 point stop, 1 point variable cost and INR 40 fixed, estimated one-lot stop risk is INR 2540, 3290 and 3540 respectively. Even modeled variable and fixed costs alone are INR 540, 690 and 740, exceeding initial INR 500 risk budget. Do not narrow stops or raise risk to force fills. SBIN full direction diagnostics absent from pasted excerpt. Its earlier 102 PE rejections are established.

The option-only flag removes the configured but unmodeled hedge from the experiment; the report's whole_strategy_pnl_complete=true must not be read as full coverage or portfolio profitability. Retrospective selection, independent allocations, no broker fills and no forward evidence remain. Production calendar integration still pending. No live authorization or deployment.

Next research: use existing saved receipts to audit matched contract-day coverage and concurrency before any further Snapback tuning; evaluate Extended PCR independently and APEX using existing saved evidence. Freeze prospective CE/PE baseline and candidate for independent observation, no optimization on this same sample.
