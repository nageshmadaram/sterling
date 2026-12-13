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
