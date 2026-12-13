# Frozen Snapback replay — 2026-12-07

Evidence: operator-supplied SSH transcript for commit a40a24848ad5ddd11dad6bea9930a5ceebf75c06, not independently retrieved or cryptographically verified here. Original report retained on operator workstation at .runtime/cas-research-GuIsBd5F/frozen-comparison.json. No credentials or report contents copied to repository. Date range 2026-11-09 through 2026-12-04. The 21 new date-effective session tests passed on the workstation (0.37s). All 12 frozen contracts evaluated; no execution errors, skips or unresolved positions in either mode. Every contract has incomplete requested-session coverage: 138/216 contract-sessions (63.8889%). These are not 138 independent market days.

| Mode | Baseline trades | Baseline net INR | Challenger trades | Challenger net INR | Delta INR |
|---|---:|---:|---:|---:|---:|
| ultra_scalping | 116 | 7036.75 | 99 | 5785.75 | -1251.00 |
| scalp | 115 | 7011.75 | 98 | 5923.25 | -1088.50 |

Scalp baseline win rate 43.5%, challenger 47.9%. Worst individual option close-mark drawdown INR 3250.75 vs 3691.50; worst individual intrabar low stress drawdown 8611.00 vs 4247.50. Neither is a combined portfolio metric. Modes overlap and must not be added.

Only NIFTY PE and BANKNIFTY PE have trades. Scalp NIFTY PE net INR 854.75 vs -401.75; BANKNIFTY PE 6157.00 vs 6325.00. Additional hypothetical cost per round-trip premium unit, summed only on observed closed trades, gives:

| Extra points | Baseline scalp subset INR | Challenger scalp subset INR |
|---|---:|---:|
| 0.5 | 4149.25 | 3508.25 |
| 1 | 1286.75 | 1093.25 |
| 2 | -4438.25 | -3736.75 |

These derived sums do not replace the report's unavailable whole-universe stress metric. No fills, futures hedge, portfolio concurrency, date-effective historical instrument master, or independent untouched holdout established. Current candidate loses net P&L and does not merit global replacement. BANKNIFTY-specific apparent benefit is exploratory, not permission to specialize based on this sample.

Source inspection: SnapbackConfig defaults allow_fade_down=False, capital INR 100000, scalp risk 0.5%, stop 4 points, variable round-trip cost 1 point, fixed cost INR 40, hedge_mode=index_futures. The CE arm was disabled by default; no conclusion about bullish signal profitability. With these defaults the initial one-lot risk ceiling is floor((500-40)/(4+1))=92 units before stricter budget constraints. Stock zero-trade cause must be distinguished using per-contract rejected_plans and actual lot metadata; do not increase risk to force trades. No evidence here of an option-only whole-strategy result because the replay omitted the configured futures hedge. 

Next: read existing report rejection counts; instrument a directional signal/admission funnel, isolate optional bullish and option-only experiments, freeze policies for independent paper evaluation. Integrate revised market-hours policy with callers and expiry identity independently of profitability tuning. Live activation unchanged; no deployment or promotion.
