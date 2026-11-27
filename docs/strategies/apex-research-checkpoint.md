# Sterling Apex — research mandate and checkpoint

The original internal identifier appears in historical paths and revisions only. This is a historical record, not the latest implementation status; see `apex-market-data.md` for the current API and configuration naming.

## Revised objective (2026-11-27)
- One gross premium point is the minimum **target**, not a ceiling, guarantee, or requirement to hold a losing position.
- Individual stock options only; prefer larger lots (1,000+ units); initial one-lot size; no index options.
- Preserve existing strategies and reuse Sterling's infrastructure. Zerodha Premium API is the initial feed; no new paid data feed is required to begin.
- Fixed one-point trailing is a comparison baseline, not a mandatory policy. Compare immediate target exit, fixed ladder, volatility-sensitive trailing, momentum/continuation failure exits and time limits on identical causal observations.
- Choose policies by out-of-sample net expectancy, downside tails, drawdown, execution feasibility and stability; track gross one-point success separately from net P&L. No fixed daily trade quota.
- No real orders or live activation until authorized and validated. A desired stop or displayed book is not confirmed protection or a fill.

## Current implementation checkpoint
Revision tested: `5bea0c32620d31ffadde5d8193c0787ac52b0784`.
22 focused pytest cases passed in an isolated local run; all five source/test Git blob hashes matched GitHub. Cloud box execution was blocked by depleted credits. The full Sterling suite and production integration have not been run.

Implemented: price-plan tick rounding, fixed ladder baseline, full-lot displayed-depth VWAP and worst price, rejection of stale receipt timestamps and invalid books, experimental adaptive desired-stop and exit decisions.

Not implemented: trusted feed adapter (exchange timestamps and connection epoch), instrument metadata/stock-only eligibility, causal entry feature pipeline, calibrated probability model, replay event labeling and censored outcomes, paper order and fill lifecycle, shared portfolio risk integration, persistence, UI, profitability evidence and release.

The adaptive exit policy consumes an externally supplied continuation signal and trail distance. Neither is learned or validated yet. Full-lot depth is a snapshot estimate, not a fill simulation; integration must account for latency, cancellations, partial fills and actual position quantity.

## Next implementation order
1. Map existing Kite streaming and instrument metadata contracts. Normalize snapshots and reset freshness on disconnect.
2. Add stock-only eligibility, candidate ranking and a paper-only recorder with explicit provenance and retention controls.
3. Construct first-passage target/stop/time-out labels; preserve ambiguous and missing-data observations.
4. Establish simple statistical baselines before more complex models; use chronological held-out sessions and calibrated probabilities.
5. Compare exit policies including early invalidation and adaptive trails; measure realized vs observed target hits.
6. Integrate with existing risk and paper lifecycle, then operator UI and durable recovery.
7. Verify with authentic forward data and realistic execution assumptions. Publish gross/net results, uncertainty and losses. Do not claim profitability merely from unit tests.

## Continued implementation checkpoint
Code revision: `6d6ea6c1284a6b803845795be373c8412c68ba83`.

Added stock-only scanner, causal momentum features, explicit research entry rules and early invalidation, first-passage target/stop labels, observed-success bounds retaining censored outcomes, a composed evaluation pipeline, and a pure Kite option/underlying pairing adapter. The original 22 tests passed at the earlier revision only; newly added tests have not yet been executed. No claim of calibrated probabilities, observed fills, or economic performance is justified.

Integration findings: `app/services/exchanges/kite/ticker_manager.py` owns account-bound streaming and refcounted subscriptions; `app/services/exchanges/kite/ticker.py` decodes full ticks and clears cached ticks on disconnect. Apex must reuse that stream with per-instrument receipt timestamps and connection generation, without delaying protective-order monitors. `frontend/src/components/kite/AdaptiveEdgeRightSidebar.tsx` hosts the current strategy boards; use existing strategy navigation and components rather than a separate app.

Remaining: trusted stock universe construction, owned subscription lifecycle and receipt/epoch capture, bounded observation history and persistence, live read-only scanner integration, data collection and calibration, paper execution/risk reservations and recovery, authenticated API, frontend strategy board/settings, focused integrated verification, merge and deployment. No live order placement or strategy activation. Independent reviews, CI and full-app suites waived by operator; do not record those as passed.
