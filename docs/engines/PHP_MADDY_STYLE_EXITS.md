# PHP entries with Maddy-style exits

This is a read-only candidate alongside the existing PHP signal board. It does not place orders or claim to reproduce Market Maddy's private formula.

The PHP engine, entry geometry, direction, event ordering and entry prices are unchanged. A separate account/session observation book receives each existing PHP transition. It retains that entry and its static initial stop, and computes the adjacent target using the explicitly named legacy V4 candidate geometry. Unsupported outer rungs and targets on the wrong side of the PHP entry are unavailable; no extrapolated rung is substituted. A target or stop observation closes that modeled signal without generating a reverse entry. It waits for the next PHP transition. If PHP replaces a signal before its separate exit is observed, the prior lifecycle is unresolved, not assigned a fabricated close.

Target and stop crossings use actual ticker or quote observations, including the observed crossing price rather than assuming a fill at the target. An entry observation already beyond the candidate target or stop is skipped. Candle proxies can neither admit observed entries nor settle exits. Gaps longer than 75 seconds, invalidated PHP state, feed failures, overflow and session end are explicit unresolved states. This threshold is a data-quality rule, not proof that smaller gaps contain every price. The recent history is bounded to 128 records; cumulative counts and the last eligible entry for each instrument are separate from a durable trading ledger. Account and session isolation comes from the existing PHP runner. This observes that runner's existing symbol scope; it introduces no instrument scanner or expanded static universe.

## What December 16 established

Recorded publisher levels changed for the same opening price and rung within the day. For ABB (open 7434), high1 appeared at 7499 and later 7504, while the configured PHP profile calculates 7516. Index rungs changed too. This excludes a single immutable open-percentage table as a complete description of all the observed displays; it does not identify why the publisher changed them.

The receipt-aligned diagnosis uses only the latest local snapshot at or before a reference response (maximum age 30 seconds). It distinguishes different direction/rung state from different prices at the same state. Conditional geometry comparisons consume the displayed publisher rung solely to diagnose arithmetic; they do not predict that rung or select a production profile. Missing publisher rows are never filled forward or interpreted as exits. Early source gaps and the local snapshot writer starting at 09:32 prevent claiming the first true causal divergence.

`diagnose_stepup_php_prices` writes this audit without modifying source files. `replay_stepup_php_hybrid` streams a byte-bounded prefix of genuine ticker evidence through the actual PHP factory, giving both exit candidates the same PHP signals. It records input and signal digests and per-symbol clocks. It is ticker-only and cannot be equated with the live runner's candle-plus-ticker reconstruction. No option depth, executable fills, costs or profitability are inferred. The V4 candidate fitting more displayed levels is in-session diagnostic evidence, not an out-of-sample validation or proof of Maddy parity.

## Verified correction and use

The strategy contract endpoint previously returned V4 factors although the PHP runner actually used the December 14 profile. It now reports the running factory's configured profile/factors and its stop/target equality policy, with the hybrid candidate separately identified. This is a reporting correction, not a silent change to PHP entry calculations.

1. Connect the intended Kite account and open Arc → Signals → StepUp.
2. Open **PHP + Maddy-style exits**. Read entry/target/stop observations and unresolved/skipped reasons. There are no order controls.
3. Compare the **StepUp PHP** tab: its entries still come from the same PHP engine. The hybrid tab has independent lifecycle status.
4. Replay retained evidence to compare the candidates; check opening timestamps, gaps and explicit unresolved outcomes before interpreting counts.

All raw December 16 evidence and reports remain retained. Ubuntu is the execution host until the owner explicitly resumes InstaBox. Publication/deployment and actual checks are recorded in KITE To-do; this document alone does not establish that a release is deployed.
