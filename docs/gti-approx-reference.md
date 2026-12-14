# GTI-Approx reference research port

Private research only. Unofficial approximation, not the original proprietary indicator.
Default settings only: 3/5-minute confirmed NIFTY spot OHLC paired with futures volume,
daily/weekly profile, 70% value area, 30/50 bins, 15-point bands, daily TR SMA(14)
compression 0.8, soft bias, A-close and three-attack B, 2 signals per day,
one position, 90-point cap, nearest eligible zone or 1.7R fallback.
No broker/orders, no option price simulation, no live authorization.

Deliberate source semantics: zone consumed before stop validity; A takes priority;
first B confirmation consumes its attack state even if blocked; confirmation
checked before timeout; 11:15 is bar opening cutoff; TIME exit uses close of
bar opening at/after 15:15. These are not executable fill assumptions.
Strict input checks reject partial prior sessions, gaps and unconfirmed bars;
exchange calendar completeness and futures roll alignment remain caller obligations.
First observed week is conservatively excluded until a week boundary is seen.
The source's break-mode and alternative settings, plotting and discretionary
checks are not implemented. Independent source parity and tests have not yet run.
Next: account-scoped Kite historical loader, date and freshness API, workspace
tab adjacent to StepUp, index-only signal cards then separately validated option
quotes and fill replay. Do not claim profitability from index R.

## Initial workspace integration
Read-only authenticated /api/v1/gti-approx/signals and GTI-Approx tab next to StepUp, with date and 3/5m controls. The loader demands complete regular-session spot and futures slots, refuses unknown calendar years and uses one currently listed NIFTY future (not a continuous roll series). Missing older or current history is surfaced as an error. The candidate cards display index stops/targets only. Historical expired contract catalog, actual option quotes, premium stops, parity verification, build and deployment remain outstanding.


## Option research integration
POST /catalog captures the fresh authenticated NFO master subset for NIFTY, once per account/session, before 11:20 IST. It retains a digest and receipt time, not proof of exchange completeness. Earlier signals cannot use a later snapshot. Capture is manual, not yet scheduled. Retention removes rows older than 90 days on subsequent captures for the same scope.
GET /option-research requires explicit round-trip fee and per-side slippage inputs. Closed index signals select nearest expiry and strictly ITM strike from the captured catalog, verify unchanged contract metadata in the current broker master and use confirmed minute premiums. Expired contracts require a separate immutable candle archive; currently unavailable. Open positions are not evaluated. Stop trigger is 35 premium points, not a maximum realized loss: gaps and slippage can exceed it. Net P&L is modeled OHLC fills, not executable quotes or actual fills. No complete P&L for any unresolved candidate. UI exposes capture and evaluation controls with no order action.
Remaining: scheduled capture, expiry-safe premium archive, front-month roll and independent parity, backtest evidence, CI and deployment. No promotion or live execution.


## Opt-in daily collection and expiry-safe replay
Set STERLING_GTI_RESEARCH_SCOPE to the exact 64-character research.scope(user_id, account_id) digest in the backend service environment only after operator provisioning. Empty or invalid scope is inert. The collector uses the existing connected active real Kite account; it never places orders or changes execution settings. At 08:55–09:15 IST it attempts one immutable catalog capture, and at 15:23–15:29 it captures both 3m/5m index replay snapshots plus complete premium windows before expiry, retrying at one-minute intervals. The 15:15 exit rule must be resolved and all minute candles must be present. The index archive is an end-of-strategy-window snapshot, not the final 15:30 market close. No historical backdating or current-token substitution. Each archive is capped at 512 KiB and captures refuse if the state filesystem has less than 512 MiB available; records are pruned after 90 days on subsequent successful captures. Existing catalog records are also retained for 90 days. Historical option research checks the immutable archive first, binds it to the original catalog digest and supports cost sensitivity without expired broker data. Unarchived sessions still have the earlier proxy and availability limitations. Collection is not enabled by default and has not been exercised on the broker.


## Observed futures roll and performance reporting
The additional collector records the nearest listed NIFTY futures identity before the regular open, includes the expiry day, and switches to the next observed nearest expiry on the next session. It attempts full spot/futures 3m and 5m evidence capture at 15:31–15:45 IST, only while the original contract identity remains available. If the broker removes the expiring contract before full-day retrieval, that session remains missing; no historical token substitution. The complete 40-calendar-day warmup must be available to use the observed roll convention. Until then the original single-listed-future proxy remains explicitly labeled. This does not establish TradingView continuous contract parity. Daily roll records are immutable, bounded and retained for 90 days.
GET /performance and the workspace Historical performance section evaluate archived sessions with explicit cost inputs, separating volume conventions and excluding incomplete sessions from metrics. Missing sessions are not zero-trade days. Profit factor is null when there are no losing trades; drawdown is closed-trade drawdown, not intratrade marked equity. Coverage, net P&L, win rate, expectancy and premium stop counts are exposed. No promotion eligibility or executable fill evidence. No actual historical performance is established by the implementation.


## Independent reference comparison and cost stress
Run from backend: `python -m scripts.verify_gti_approx_parity /absolute/path/reference.json`.
The fixture schema is gti-pine-parity-v1, settings pine_v6_defaults, reference_source (provenance description), interval 3 or 5, as_of (timezone-aware ISO timestamp), bars (arrays [timestamp,open,high,low,close,futures_volume] with full warmup), and expected_sessions (consecutive supplied sessions with date, compression_count, bias, no_trade, skipped, signals). Each expected signal includes side (CE/PE), signal (A-close/B-3attack), zone, signal_at (bar close), status, entry, stop, target, exit_bar (bar open), exit_reason (normalize TIME 15:15 to TIME), exit_price; unresolved fields must be explicit null. Numeric level comparison tolerance is 0.05 index points. Reference output must come from an independent Pine execution with identical market input and default settings, never from Sterling itself. A passing fixture is scoped to those sessions and cannot establish proprietary GTI parity or executable returns.
Historical performance now optionally computes five cost scenarios: base, +0.5 and +1 premium point slippage per side, +25% fees, and +50% fees with +1 point slippage. Cost scenarios must retain the identical complete-session, volume-basis and trade-count cohort or their comparison metrics are suppressed. User-supplied fees are not a statutory brokerage calculator. Existing premium fills use idealized minute-open timing at confirmation; transport/polling latency and spread/size are not validated, and the cost stresses do not substitute for a latency experiment. No real capital return is implied.


## Independent TradingView CSV export (private source remains outside Git)
From backend, generate an observation-only copy locally:
`python -m scripts.gti_pine_reference_export instrument /private/path/source.txt /private/path/reference.pine`.
Paste the generated script into Pine Editor on a standard NSE:NIFTY 3m or 5m chart with default settings, then export chart data including indicator plots and ISO timestamps. Export all loaded bars from bar index zero, starting at the opening bar of a complete regular session, with at least 14 prior complete sessions and a completed prior week before the comparison interval; do not use Heikin Ashi or cropped/missing sessions. The tool checks exact chart identity, 0.05 tick, timeframe, default settings and futures volume selection. It fails closed if TradingView does not expose the full initialized history. Example (dates illustrative; use actual completed export coverage):
`python -m scripts.gti_pine_reference_export compare-csv /private/path/reference.csv --interval 5 --start 2026-11-18 --end 2026-11-18 --reference-source "private TradingView Pine v6 chart export" `.
A no-trade-only export may match context but cannot pass signal parity. The original Pine source is not committed or published. No native Pine compilation or real chart export has yet been established by the Python adapter tests.
