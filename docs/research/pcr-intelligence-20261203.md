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
