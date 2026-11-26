# Arc strategy engines — deeper root-cause audit (supplement to PR #829)

Date: 2026-11-25 | Source baseline: `b535eca9bbcfc840f6f421404b0b447d9b925552` | Mode: source review and historical research review; **not a current host or broker verification**.

Read together with `arc-strategy-backtest-root-cause-ledger.md`. This addendum examines **why generated signals, historical returns, live entries and exits do not agree**. The former KITE workspace is now called **Arc** in user-facing instructions; internal Kite service names are not renamed here.

## Executive diagnosis

This is **not one root cause**. Four independent categories must be disentangled:

1. **Wrong research inputs**: fake/replaced market data and missing provenance.
2. **Non-equivalent algorithms**: unified backtest strategies and execution models differ from the live production strategy implementations.
3. **Simulation mathematics/lifecycle defects**: ambiguous intra-candle sequencing, partial-exit accounting, absent open-position MTM, and unreliable annualized metrics.
4. **Genuine insufficient or negative economic edge**: previously recorded out-of-sample tests fail required evidence gates. Making code technically correct cannot manufacture profitability.

All source-confirmed entries are **confirmed only in inspected source**, not assigned as the proven cause of any particular real trade.

## Additional findings (beyond ARC-STRAT-001..014)

| ID | Severity | Evidence level | Root cause / exposure | Required correction and acceptance |
|---|---|---|---|---|
| ARC-STRAT-015 | P0 | CONFIRMED-SOURCE | In `unified_engine.py`, Adaptive Edge tranche A can be marked filled on current bar high/low **before** checking whether its hard stop was also hit. No recorded OHLC order can establish which occurred first. | If both stop and target are touched in a bar, use adverse-first fill, explicit uncertainty, or finer event/tick data. Never assert a favorable execution sequence from OHLC alone. |
| ARC-STRAT-016 | P0 | CONFIRMED-SOURCE | Dynamic trailing stop uses current candle's full-bar MFE and **close** to tighten the stop, then compares it against that **same bar's** low/high; newly determined stop cannot be assumed active earlier in that candle. | Apply newly determined trails on **next** eligible bar, or reconstruct and timestamp event-level trail updates from actual tick data. Test both high-first and low-first trajectories. |
| ARC-STRAT-017 | P0 | CONFIRMED-SOURCE | After tranche A is flagged closed, the backtest postpones accounting of its P&L until the final tranche-B exit; quantity is not reduced in the open-position state and separate tranche exit commissions are not applied. | Model two distinct fills, quantities, fees and realized P&L; mark partial holdings to market; recover correctly if tranche B remains open at test end. |
| ARC-STRAT-018 | P0 | CONFIRMED-SOURCE | Daily/candle equity curve and drawdown are computed from **realized cash after closed trades only**, ignoring open-position MTM, floating drawdown, margin and gap risk. | Record mark-to-market equity at every observation, plus realized cash separately; compute peak-to-trough on total account equity, and reconcile the terminal position. |
| ARC-STRAT-019 | P0 | CONFIRMED-SOURCE | A position still open at the end of the input candles is neither closed nor reported in the unified return. A prior tranche A partial exit can disappear from report as well. | Return explicit open-position state, last quote and MTM exposure; do not silently conclude the strategy made no loss when risk remains. |
| ARC-STRAT-020 | P1 | CONFIRMED-SOURCE | The engine's strategy descriptions/pickers are not equivalent to live: unified `supertrend` uses two SuperTrend lines and EMA50, while documented live SuperTrend uses three STs and HA; `adaptive_edge` unified is price/VWAP breakout, while runtime executes `run_strategy_semantics_pipeline`. | Distinct IDs and strategy-version manifests; map UI to the **identical production signal function** for comparable replay or label the unified replay exploratory. Add golden-vector signal-parity checks. |
| ARC-STRAT-021 | P1 | CONFIRMED-SOURCE | Missing `volume` is replaced with constant `1000.0` in unified engine, which makes `has_vol` true. The intended no-volume branch is bypassed and volume-surge/VWAP logic operates on fabricated volume. | Fail closed for volume-dependent strategies or mark invalid/unavailable volume explicitly; test flat fabricated volume is never treated as true tape. |
| ARC-STRAT-022 | P1 | CONFIRMED-SOURCE | Missing candle timestamps are silently replaced by `pd.date_range(end=now())`; the engine assumes `dt.hour` represents IST for the 09:15 toxicity window and 15:15 session cutoff without requiring exchange-local normalized timestamps. | Demand authentic timezone-aware exchange timestamps, preserve source time zone, convert to Asia/Kolkata before strategy cutoffs, and reject unknown chronology. |
| ARC-STRAT-023 | P1 | CONFIRMED-SOURCE | `_compute_metrics()` references `df["dt"]` even though `df` is **not defined in that function**. The exception handler unconditionally substitutes `total_bars / 75` as calendar days, so reported CAGR does not use true elapsed dates. | Pass start/end timestamps directly, assert finite return and elapsed duration; test intraday versus multi-day cases. |
| ARC-STRAT-024 | P1 | CONFIRMED-SOURCE | Sharpe annualizes **per-trade** returns using `sqrt(252)` as if they were daily returns; Sortino substitutes `sharpe * 1.5` when downside dispersion is unavailable; profit factor is hardcoded to `99.0` when no losses were observed. | Derive time-weighted daily/equity-series returns and use explicit undefined/not-estimable values. No fake finite ratios. |
| ARC-STRAT-025 | P1 | CONFIRMED-SOURCE | MAE and MFE use the **entire exit candle's** high/low even if simulated stop, target, or reversal occurred first; exposure after an exit is incorrectly counted in excursion statistics. | Compute excursions only while position open, using ordered ticks when possible; otherwise bound estimates with stated uncertainty. |
| ARC-STRAT-026 | P1 | CONFIRMED-SOURCE | Unified backtester models option economics as fixed moneyness delta and ATR theta against estimated premium (~1% spot), with no real strike/expiry option prices, stochastic IV, gamma, liquidity or actual fill checks. | Treat as a separate theoretical sensitivity simulator; for approval require exact option token, strike, expiry, premium candles, spread, bid/ask, fees, fills and expiry management. |
| ARC-STRAT-027 | P1 | CONFIRMED-SOURCE | Adaptive Edge V2 applies half the requested slippage relative to baseline (`eff_slippage = req.slippage_points * 0.5`); V1/V2 improvement includes a changed cost assumption, not just a changed strategy. | Use equal friction and execution assumptions for V1 vs V2, then separately evaluate fill improvement with actual spread/quotes. |
| ARC-STRAT-028 | P1 | CONFIRMED-SOURCE | SuperTrend ATR uses a simple rolling mean (rather than standard Wilder/RMA), RSI also uses SMA of gains/losses; labels such as “Triple SuperTrend”, “RSI divergence”, “institutional volume profile/gamma walls” exceed the actual unified computations. | Rename these indicators and strategies to implemented definitions, or implement the documented definitions, then freeze test vectors. |
| ARC-STRAT-029 | P1 | HISTORICAL RESEARCH EVIDENCE | June 2026 SuperTrend option study: **0/60 distinct configurations** had positive out-of-sample net performance; reported full-history gains were IV/regime sensitive. This shows no established OOS edge in the **tested options wrapper** — not that every conceivable SuperTrend variant fails. | Halt profitability claims for that configuration; separately test market-realistic option premium and risk-matched baseline, OOS windows and costs. |
| ARC-STRAT-030 | P1 | HISTORICAL RESEARCH EVIDENCE | August 2026 Adaptive Edge F-102 calibration: **zero directional calls** in both recorded runs, accuracy below majority-class baseline. This explains **correctly blocked** entry decisions for the tested model/horizon; no evidence supports loosening the conservative-EV gate. | Preserve eligibility gate; investigate feature fidelity, labels, horizon and trade-premium excursion probabilities with prospective data. |
| ARC-STRAT-031 | P1 | HISTORICAL RESEARCH EVIDENCE | October 2026 Snapback OOS restatement: 198 modelled trades and 13.05% drawdown; did not meet predeclared 300 authoritative trades and ≤10% MTM drawdown release criteria. | Do not equate modelled historical P&L with certified real fills; gather authoritative paper/shadow/broker evidence, risk-match and reconcile. |
| ARC-STRAT-032 | P1 | HISTORICAL AUDIT, REVALIDATE | 13-Nov audit observed Snapback scalp settings advertised as live limits but only enforced in its backtest path, plus 5% configurable scalp risk versus documented 2% product cap. Current deployed state is **unknown**, and current source must be independently retraced before calling this still open. | Re-audit exact live enforcement paths and risk gates; eliminate unbound knobs or disable them with explicit settings scope. |
| ARC-STRAT-033 | P1 | REPORTED, UNKNOWN RCA | Strategy create/edit/update/activate failures, mismatched live entry/exit and broker P&L were reported by the user, **not reproduced** by this GitHub source audit. | Capture redacted API response, config revision, ownership/permissions, persisted strategy ID, rejection reason, event journal, broker acknowledgement, GTT and exit/fill reconciliation. |

## Code anchors and mechanism

- [Unified trade loop, tranche and stop order](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py#L403-L560): same-bar high/low, tranche A and trail interaction.
- [Trade close and realized equity](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py#L559-L700): complete trades only; open-position lifecycle and accounting.
- [Candle data normalization](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py#L344-L370): synthetic volume and inferred timestamp branch.
- [Metric calculations](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py#L736-L879): realized drawdown, CAGR's undefined `df`, Sharpe/Sortino/profit factor.
- [Signal definitions](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py#L110-L323): compare actual indicator implementations with displayed descriptions.
- [Runtime Adaptive Edge semantics](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/adaptive_edge_strategy.py): `run_strategy_semantics_pipeline`, distinct from unified replay price breakout.
- [Real-data loader](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L165-L319): original upstream source/proxy issues.
- [June SuperTrend OOS study](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/kite_st_permutation_backtest.md).
- [Aug Adaptive Edge calibration](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/adaptive-edge/F102_CALIBRATION_RESULT.md).
- [Oct Snapback evidence gate](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md).
- [Nov historical execution-path review](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md).
- [Nov live SuperTrend audit](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md).

## Explain the observed outcome without inventing causality

Three non-exclusive observations must be kept separate:

- **Backtest reported gains/losses** could be unreliable because data, instruments, trade order, option premiums, cost assumptions and MTM are not all authoritative.
- **Live strategy not entering** may be a correct refusal due to insufficient expected-value evidence, historical eligibility gates, SAFE_MODE, market hours, stale data, authentication, limits or missing protective orders. Capture the **actual gate code** before labeling a failed entry.
- **Real broker losses** may arise even with correct code when expected net edge is negative or spreads, fees, IV/theta and execution gaps overwhelm a small directional edge. Without timestamped fills and snapshots, attributing a specific loss to a single mechanism is **unknown**.

## Root-cause remediation order

1. **Truth/provenance:** finish fail-closed historical data and no proxy-symbol paths; add authentic candle/tick identity and timezone validation.
2. **Simulation correctness:** replace ambiguous same-bar exit ordering; mark partial fills and open holdings; recalculate account MTM and reliable metrics.
3. **Same algorithm:** replay actual production strategy hashes/config and executable trade rules, not similarly named prototypes. Build exact-signal parity tests.
4. **Economic realism:** account for real option contracts, IV, bid/ask, fill probability, exchange costs, expiry, margins, and adverse gaps. Use matched OOS/forward evidence with null benchmarks.
5. **Operator workflow:** reproduce create/edit/version/activation and each rejected entry using Arc account-scoped, redacted read-only diagnostics. Track root cause per incident.
6. **Release:** isolate test-only changes, run targeted/full suite plus independent approval and exact deployed SHA checks. Preserve SAFE_MODE, no broker order/kill-switch/grant mutation. **Never bypass live gates because a strategy is losing.**

## Audit limitations

The backend fix candidate `fix/arc-backtest-data-integrity-20261125` currently addresses **only upstream data substitution/unavailability** and has **not been executed against provider-backed test runs**. This document is an additional **source-based diagnosis**, not evidence that the remaining engine defects are fixed. The live Arc > To-do database and user's broker ledger are not attached here; their state cannot be represented as known.
