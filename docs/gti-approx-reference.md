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
