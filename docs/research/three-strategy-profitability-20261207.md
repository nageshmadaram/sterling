# Priority strategy profitability research — 2026-12-07

Owner scope: Snapback, Extended PCR, APEX. Supertrend stays unchanged; the separate archive PR #978 is independent. All work is research-only; no broker orders, permission changes or live activation.

## Actual evidence at the start

The October 22 Snapback report (docs/operations/snapback_timeframes_backtest_2026-10-22.json) records 190 modeled scalp trades, INR 19,630 net on completed rows: NIFTY PE INR 13,452 (100 trades), BANKNIFTY PE INR 6,178 (90 trades). Ultra-scalping: INR 19,944 from the same two contracts and counts; these are overlapping experiments, not independent profits. Both modes have 12 requested contract rows: eight completed, three errors and one skipped. Six completed rows have zero trades. Three stock put rows failed due to the old rejected-plans reporting bug. The later reporting fixes cannot retroactively fill in missing outcomes. No whole-strategy or forward profit claim is supported by these results.

## Frozen research priorities

1. Snapback: rerun the corrected existing backtest_snapback_timeframes.py on dated instrument coverage, compare baseline with the already implemented cost-feasible challenger. Keep option-only and hedged results separate. Test entry, profit protection and realistic cost/headroom rather than selecting historical winners.
2. Extended PCR: use the existing frozen chronological study and price-only baseline, six-principle and omitted-feature arms, with matching observed quote/depth costs. Run independent PCR first. Testing PCR as a Snapback filter is a separate predeclared paired experiment; it is not enabled by this change.
3. APEX: use the existing consolidated validation CLI, immediate-target baseline, candidate probability gate and trailing comparison on normally closed, frozen session captures. Evaluate latency and depth; missing continuation is unresolved.

No candidate is selected solely because its training period is profitable. Simple and complex candidates face the same evidence requirements. Compare each policy within its own strategy and budget first; no cross-strategy ranking from unmatched samples.

## Shared screening utility

`node scripts/compare_strategy_session_evidence.mjs input.json`
`node --test scripts/compare_strategy_session_evidence.test.mjs`

Use the native reports above as the primary evidence. For this offline utility, a verified export adapter must normalize complete matched session outcomes to integer INR paise. Required JSON: schema=sterling.session-comparison.v1; strategy=snapback, extended_pcr or apex; baseline_id; candidate_id; frozen_before ISO date; source_sha256 (64 lowercase hex); allocation_paise; ordered holdout_sessions ISO dates; baseline and candidate arrays with one row per date: date, complete=true, unresolved=0, closed_trades, gross_paise, cost_paise. Include no-trade sessions with zero gross/cost; no unresolved or fabricated zero outcomes. The caller must document common capital and universe, source digests, receipt coverage and whether all actual/model costs are represented. Do not convert PCR sample results into portfolio returns without independently established portfolio accounting.

The screen reports net and daily-close drawdown under 1x/2x/3x reported costs, baseline-to-candidate increment, and screening blockers for inadequate sample, lack of improvement, nonpositive stressed net and daily-close drawdown over 10% allocation. 60 sessions and 300 closed trades per arm are screening floors, not evidence of sufficiency. The script cannot authenticate inputs or enforce point-in-time freezing, calculate intraday drawdown, prove confidence bounds, or certify a strategy. Native promotion gates remain authoritative.

Implementation status: the comparison function passed 17 in-isolate synthetic assertions prior to commit. The separately committed Node regression suite and CLI have not run on the Sterling host. Real strategy adapters, replay/capture runs, independently verified held-out results, session-clustered confidence bounds, multiple-testing control, intraday risk evidence and production deployment remain outstanding. No market evidence has been newly generated in this batch.
