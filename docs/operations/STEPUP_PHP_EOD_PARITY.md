# StepUp PHP end-of-day parity correction

PHP chooses each new state's stop-distance price band from the actual observed transition price, then holds that stop until the next state transition. The entry and target remain open-anchored ladder prices. Shared engine defaults retain entry-based bands; PHP enables the separate behavior in its common live/replay factory.

The retained 14 December publisher display has BHARTIARTL entry2000, target2022, BUY stop1992, last reversal observation2007.6. Using entry2000 selected a seven-point band and stop1993. The observed reversal belongs to the eight-point band, giving1992. A subsequent1992.5 observation must not prematurely reverse this BUY. Incorrect reversal also changes the later direction and target/rung path. This regression sequence is synthetic; it does not claim to reconstruct the publisher's missing intraday history.

The retained external end-of-day fixture tests all42 rows at the publisher-displayed direction, entry rung and transition price: entry, target and stop geometry match42/42. Those labels are test expectations only; they never enter live engine state. This is conditional geometry verification, not independent prediction of all final rungs or intraday signals. Publisher private source is unavailable; the observed-transition stop rule remains an externally inferred rule.

A session-open fixed band was rejected: the independent9December DLF reference shows a four-point stop at entry786 despite open801. That counterexample is consistent with transition-price bands, rather than a session-fixed opening band. No symbol-specific overrides are used.

The surviving14December local ticker tape begins after the opening. A final snapshot does not identify all intervening crossings. Full end-of-day causal parity remains unverified until a common complete session is independently recorded. Never derive a final rung from the publisher's label or invent high/low crossing order. Settlement quotes remain separate from regular-session signals.

Verification:
1. Run the PHP directional and causal replay tests. Inspect the boundary reversal regression and retained external geometry fixture.
2. Open StepUp PHP after normal authenticated hydration. The backend uses the same PHP factory for live and reconstructed state; stop distance stays fixed between transitions.
3. Compare final direction, entry rung, entry price, exit target and stop against a same-session reference, preserving clocks and missing-history status. A conditional fixture pass is not this acceptance check.

No Unified/Next strategy thresholds, live-entry authorization, account state or broker order handling are changed.

Actual checks:71 local PHP directional, causal replay and signals tests passed. Source-only InstaBox verification passed42/42 conditional external geometry rows, the false-reversal sequence and shared-default isolation. A matched before/after reconstruction using the retained9December minute-close inputs matches only2/42 complete EOD reference rows in both versions. This older snapshot does not validate the newer14December inferred ladder profile; the correction causes no change in that aggregate match count. Broader historical parity remains unresolved.
