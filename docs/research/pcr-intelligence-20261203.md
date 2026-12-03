# PCR Intelligence: research-only first increment

Scope: original six-point PCR approach; no book-derived models. Existing Extended and account/venue/source freshness gates remain mandatory. No broker actions, orders, paper fills or live authorization.

## Current implementation
- Apex-inspired observation cards with identity, reported underlying value, oldest option quote time, strike, expiry, reported LTP, expandable OI/IV.
- Manual in-memory same-contract snapshot comparison: additions/reductions and bounded imbalances. No claims of classified writing or synchronous order flow.
- Same-day NIFTY/SENSEX ATM CE+PE observation, expressly not an executable basket price.
- No validated opportunities are generated from snapshot-only inputs. No invented SL, target, entry or probability.

## Remaining implementation and admission gates
1. Audit and version historical chain/underlying data, per-leg timestamps, bid/ask/depth, volume, costs, lot sizes, contract and settlement rules. Confirm availability, source and account scope. No fabricated history.
2. Freeze a reproducible six-principle baseline; test price + OI, additions/reductions, PCR/IV, dynamic strike concentrations, limited max pain and price action with chronological out-of-sample evaluation.
3. Separate scalp, intraday, BTST, expiry directional and expiry dual premium candidates; Hero Zero restricted research only. Dual positions require synchronized executable leg quotes, equal quantity, combined debit/exit costs, partial-fill reconciliation, no atomic fill assumption.
4. Compare price-only versus PCR-enhanced hypotheses, optimized versus fixed strikes, and dynamic versus fixed exits under the same risk, costs and latency. Store rejected opportunities; no fabricated confidence or profitability.
5. Add real signal card payloads and expanded entry/SL/T1/T2 graph only after source and signal validation. Existing Apex interface and existing classic PCR stay intact.
6. Run TypeScript, unit, account/venue/entitlement regression, mobile browser tests, historical/shadow validation, independent review. Keep live entry blocked.

This is a first increment, not completed strategy implementation or release.

## Data coverage increment
Kite only. Canonical single-source read contract with explicit provider and account/venue identity. No provider mixing, fallback or order actions. Actual field coverage is computed from the admitted selected snapshot, not from published API capability. Expose validated bid/ask prices in research-only endpoint. Volume and per-leg quote timestamps were already emitted by backend; frontend now declares them. Kite raw IV is absent; existing enrichment requires positive IV, so no IV/Greeks readiness claim. TrueData already has separate credentials, diagnostics, tick/history storage and stream services; future PCR integration requires verified subscription scope, contract/unit mapping, permission for intended use and actual feed evidence. Do not treat TrueData login or historic fallback as live readiness. FYERS/Dhan/Upstox remain inactive in PCR. No automatic subscription or account changes.

## Depth and pricing increment
Research-only Kite option metadata carries validated depth (up to five levels), lot size and tick size. Legacy trading schema/reader retained. The read-only Black-76 pricing module takes explicit forward, discount, strike, side and time-to-expiry inputs; it does not synthesize IV/Greeks into the chain before a validated forward/time source is available. Forward Greeks are not spot Greeks. The one-lot book sweep estimates displayed-depth buy/sell prices; both directions must have sufficient quantity. Same-strike CE+PE estimates require equal lots, timestamps no more than 30 seconds old and no more than 2 seconds apart. These are provisional research display guards, not empirically calibrated trading thresholds; no guarantees of fill, no fees included, no orders. Cross-provider data is never combined.

Validation: isolated exact-blob copies of research_pricing.py (4cf99a02ce51fa55ac37acb801686f383c3614d3) and pcrQuoteEconomics.ts (9e2c2f35ccf01e95a861c982abcee04deac44b9c) plus pcrDataContract.ts (e423a9e1dd6faf9878eed6ec5877cecbaf608b0d) were checked in an isolated local runtime. Python IV roundtrip, parity, finite-difference sensitivities, invalid-input assertions passed; TypeScript strict compilation of the two pure modules and Node assertions for depth sweep, pair valuation and rejection cases passed. This is not an integrated repository test run. Cloud execution environment was unavailable. Full frontend/backend regression, authenticated market data and production validation remain required. No live entry authorization changed.

## Positioning history and timestamped spot increment
Optional visible-tab 30-second REST snapshot monitoring, off by default and scoped to the selected account/venue/underlying/session; no streaming assertion. Bounded browser-memory timeline (60 frames) rejects missing/invalid leg times, regressions, volume resets, changed contracts and long observation gaps. Computes PCR velocity and acceleration, incremental volume PCR, concentration-strike changes and descriptive option premium/OI quadrants. Concentration change is not proof of position transfer. Research endpoint now optionally obtains a timestamped underlying full quote and quote OHLC; no source timestamp is manufactured for LTP fallback. Aligned spot return is displayed only for advancing spot times within the alignment guard. Quote OHLC is not historical OHLCV. No historical record persistence or predictive engine added. No execution changes.

Isolated validation at 2fb8242f54301caf7e83402a6e4141bf2245c98e: strict TypeScript compilation and 12 Node assertions passed using exact Git-blob copies of pcrPositioningHistory.ts (5243f73a186f4177a9242dbc0612452488653968), pcrResearchModel.ts (667410767251b83260634eea330e0d2fe90f2f6b), pcrDataContract.ts (e423a9e1dd6faf9878eed6ec5877cecbaf608b0d) and the relevant copied functions/types from model.ts. Full Vitest, backend tests, browser and broker runtime remain unverified; the spot increment adds tests but requires execution.
