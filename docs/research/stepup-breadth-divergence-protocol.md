# StepUp: breadth divergence research protocol (pre-registration)
Status: research design only; no live orders or promotion. Freeze configuration and evidence manifest before evaluating fresh sessions.

## Hypothesis
Equal-count participation and capitalization-weighted benchmark direction measure different phenomena. Neither alone is a sufficient CE/PE signal. A narrow heavyweight move may create index/constituent disagreement rather than an unconditional reversal. Keep V1 Market (up to five) and V2 Sector (up to two per sector); compare internal policies without adding public versions.

## Reference data
- Point-in-time deduplicated NSE-first equity F&O universe; BSE-exclusive eligible securities retained. Separate editable candidates from reference membership. Benchmarks are context, not constituent votes.
- Dated, authoritative sector mapping and index constituent/weight snapshots, with source, effective timestamp and content hash. Do not substitute total market cap, today's constituents, equal weights or missing weights silently. Official benchmark cohorts may differ from the option-eligible universe; record both independently.
- Record exchange time and local receipt time; quotes available to the strategy only after receipt. Keep expected, fresh, neutral, missing and directional counts, weight coverage, membership changes and gaps. No retrospective backfill of signals. Reset persistence on membership changes and invalid gaps.
- Capture underlying prices, sector and broad benchmark prices, option instrument master, actual adjacent strikes, expiry, lot size, bid/ask and depth, volume/OI when available; record subscription and missing-data events. Use a read-only capture process independent of browser refresh.

## Metrics
For each market and sector cohort at aligned trailing horizons:
- Equal-count signed breadth, advance/decline, participation, freshness; include neutral and unknown separately.
- Equal-weight mean and median underlying returns; robust volatility-normalized returns for stock ranking, not for reconstructing official benchmark.
- Beginning-of-window point-in-time weighted return sum(w_i*r_i), with exact benchmark return independently observed. Report missing-weight mass and residual; do not call the proxy an official index.
- Absolute contribution concentration: sum largest three absolute w_i*r_i / sum all absolute contributions (undefined if denominator zero). Also report maximum contributor, effective number of weights, and leave-one-out direction. Concentration alone is not divergence.
- Breadth change, persistence, price trend maturity; keep opening gap separate from intraday direction. Distinguish mixed, conflicting and unknown.
- Candidate-excluded sector/market confirmation. Avoid adding index, sector and stock votes as though independent; preserve rank stability and position lifecycle.

## Frozen internal comparisons
C0 stock-only matched control; C1 count/median; C2 benchmark-only; C3 weighted and equal-weight agreement (conflict abstains); C4 divergence-aware, with separate index vs stock routing and independent peer confirmation; C5 C4 plus capped-weight robustness diagnostic and breadth acceleration. Evaluate V1 and V2 on the same feed, separately funded portfolios. Compare matched candidates with identical caps and exits before evaluating full policy effects. Treat opposite-market veto as an ablation; never force a reversal merely because a heavyweight dominates. No fixed universe size. Existing 80% freshness, 50% directional participation, 60% majority and 60-second persistence are starting hypotheses, not optimized values. Thresholds for new weighted/conflict metrics must be specified and frozen on development data only before independent evaluation.

## Execution and evidence
- Simulate only. Enter at next available executable ask, exit at executable bid with depth/lot constraints, latency and additional slippage stress; avoid double counting spread. Model all applicable charges, expiry and settlement constraints, partial/unresolved exits, simultaneous capital contention, and sector/market correlated exposures.
- Use independent portfolios at same starting capital (initial research comparison INR 20,000), shared timestamps/market data, identical fill and exit model, and common per-portfolio exposure limits. Do not claim more candidates means more trades or profit.
- Report paired session-level net P&L, expectancy, drawdown, capital utilization, turnover, cost sensitivity, skipped reasons, unresolved trades, tail loss, concentration and regime breakdown. Report uncertainty using session/block resampling when sample supports it, not treating cost scenarios or correlated trades as independent. No zero-trade lane called profitable. Compare incremental filter utility; control multiple testing; chronological development/validation/locked holdout; no same-session winner promotion.
- Run fresh prospective shadow sessions, including divergent, broad trending, mixed, expiry and opening-gap conditions; a calendar duration alone is insufficient. Do not pick thresholds after viewing holdout. No live activation or automatic policy promotion.

## Known integration blockers (observed on dynamic universe branch)
- research_stepup_snapshot_recovery.py retains STEPUP_UNIVERSE_42 and a hard 34 fresh-member requirement in legacy replay. Preserve legacy parity; implement dynamic replay separately before evaluating these policies.
- research_stepup_breadth_matrix.py describes frozen ATM selection and explicit non-promotion, not entry-time option evidence or weighted-sector comparisons.
- stepup_market_breadth.py currently calculates equal-count participation plus median trend return; no weighted contribution or independent benchmark divergence check in summarize_breadth.
- stepup_dynamic_scan.py is a research-only scan, with in-memory per-account state and request-driven quote collection. Its returned CE/PE watches are not executable signals. A continuous durable capture and shared paper ledger are still needed.
- No authenticated live feed or local capture was accessed in this research review. Synthetic numerical stress cases are not profitability evidence.

## Deterministic stress cases (illustrative only)
20 stocks: 3 heavyweights carry 60% total weight; 17 others carry 40%.
- Heavyweights +2%, others -1%: 15% advancing, weighted +0.8%, equal-weight -0.55%, median -1%; 75% of absolute contribution from three names. Conflict.
- Reverse signs: 85% advancing, weighted -0.8%, equal-weight +0.55%, median +1%. Conflict.
- Broad participation: 3 heavyweights and 12 others +1%, 5 others -0.5%: 75% advancing, weighted +0.824%, equal-weight +0.625%, median +1%. Agreement, not an automatic entry. Reverse signs is bearish agreement.
- Add missing heavyweight quotes, stale timestamp, missing weights, one-candidate-driven sector, duplicate listing, rank churn and simultaneous V1/V2 selection as mandatory failure-mode tests.
