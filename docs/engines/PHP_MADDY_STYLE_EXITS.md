# PHP entries with Maddy-style exits

This is a read-only candidate alongside the existing PHP signal board. It does not place orders or claim to reproduce Market Maddy's private formula.

The PHP engine, entry geometry, direction, event ordering and entry prices are unchanged. A separate account/session observation book receives each existing PHP transition. It retains that entry and its static initial stop, and computes the adjacent target using the explicitly named observed-rung-grid v2 candidate geometry. Unsupported outer rungs and targets on the wrong side of the PHP entry are unavailable; no extrapolated rung is substituted. A target or stop observation closes that modeled signal without generating a reverse entry. It waits for the next PHP transition. If PHP replaces a signal before its separate exit is observed, the prior lifecycle is unresolved, not assigned a fabricated close.

Target and stop crossings use actual ticker or quote observations, including the observed crossing price rather than assuming a fill at the target. An entry observation already beyond the candidate target or stop is skipped. Candle proxies can neither admit observed entries nor settle exits. Gaps longer than 75 seconds, invalidated PHP state, feed failures, overflow and session end are explicit unresolved states. This threshold is a data-quality rule, not proof that smaller gaps contain every price. The recent history is bounded to 128 records; cumulative counts and the last eligible entry for each instrument are separate from a durable trading ledger. Account and session isolation comes from the existing PHP runner. This observes that runner's existing symbol scope; it introduces no instrument scanner or expanded static universe.

## What December 16 established

Recorded publisher levels changed for the same opening price and rung within the day. For ABB (open 7434), high1 appeared at 7499 and later 7504, while the configured PHP profile calculates 7516. Index rungs changed too. This excludes a single immutable open-percentage table as a complete description of all the observed displays; it does not identify why the publisher changed them.

The receipt-aligned diagnosis uses only the latest local snapshot at or before a reference response (maximum age 30 seconds). It distinguishes different direction/rung state from different prices at the same state. Conditional geometry comparisons consume the displayed publisher rung solely to diagnose arithmetic; they do not predict that rung or select a production profile. Missing publisher rows are never filled forward or interpreted as exits. Early source gaps and the local snapshot writer starting at 09:32 prevent claiming the first true causal divergence.

`diagnose_stepup_php_prices` writes this audit without modifying source files. `replay_stepup_php_hybrid` streams a byte-bounded prefix of genuine ticker evidence through the actual PHP factory, giving both exit candidates the same PHP signals. It records input and signal digests and per-symbol clocks. It is ticker-only and cannot be equated with the live runner's candle-plus-ticker reconstruction. No option depth, executable fills, costs or profitability are inferred. The observed-grid candidate fitting more displayed levels is in-session diagnostic evidence, not an out-of-sample validation or proof of Maddy parity.

## Verified correction and use

The strategy contract endpoint previously returned V4 factors although the PHP runner actually used the December 14 profile. It now reports the running factory's configured profile/factors and its stop/target equality policy, with the hybrid candidate separately identified. This is a reporting correction, not a silent change to PHP entry calculations.

1. Connect the intended Kite account and open Arc → Signals → StepUp.
2. Open **PHP + Maddy-style exits**. Read entry/target/stop observations and unresolved/skipped reasons. There are no order controls.
3. Compare the **StepUp PHP** tab: its entries still come from the same PHP engine. The hybrid tab has independent lifecycle status.
4. Replay retained evidence to compare the candidates; check opening timestamps, gaps and explicit unresolved outcomes before interpreting counts.

All raw December 16 evidence and reports remain retained. Ubuntu is the execution host until the owner explicitly resumes InstaBox. Publication/deployment and actual checks are recorded in KITE To-do; this document alone does not establish that a release is deployed.

## Observed refresh audit and v2 correction

The retained HTML verifies that rung prices are latched to signal records, rather than continuously recalculated on every LTP update. All172numeric entry/target changes accompanied a new signal timestamp;34,936 LTP changes did not reprice entry/target. With absent frames and >30-second intervals excluded from transition assertions,44 observed target advances promoted the previous target into entry and64 observed reversals retained entry. A24-instrument initialization-style cohort appeared at12:37:37. This supports a state-refresh/reinitialization relationship; it does not establish a server restart, the operator action or the original initialization formula. No clock-based or reference-driven switch is added to the strategy.

The v2 exit candidate corrects globally shared stock high2 to+0.0187 and low2 to−0.0186, and explicitly supports index low4 at−0.01195. These Decimal coefficients satisfy the observed rounding constraints; the coefficients are not uniquely identified by rounded outputs. It retains all other bounded V4 candidate coefficients and does not change PHP entries. The previous candidate remains selectable by offline replay. The post-refresh conditional target check improves from68/71 to71/71 distinct targets (non-open targets56/59 to59/59). LT high2 now matches4346; Bank Nifty/Sensex low4 now match62991/83119 for the retained openings. ADANIENT's observed2399 low2 also replaces the prior2398 candidate. These are arithmetic/display corrections, not proof of correct signal selection, executed exits or full-day/future-session parity. Earlier latched initialization prices remain unexplained.

The audit verifies raw HTML hashes and parsing for the actual changed responses. It records conditional mismatches and does not feed labels into the engine. The same-input ticker replay now includes the PHP-target control, previous Maddy-style candidate and v2 candidate. All reports/raw responses remain retained.
