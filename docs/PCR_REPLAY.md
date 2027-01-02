# Extended PCR historical replay

This operator job reads data and never creates live signals, trade orders or hit records. Run it from the backend directory with the Sterling backend environment, an authenticated Kite account and one eligible enrollment.

    python -m app.services.pcr_replay_job 2026-12-31 2027-01-01

Use one to seven completed calendar days. Include the following session to check BTST exits. The job considers series represented in saved Intraday decisions and currently listed eligible index plans. A current instrument master cannot reconstruct a historical universe. Missing expired contracts remain unavailable. This selected sample cannot establish a win rate or reproduce the live scanner's sampling frequency.

## Minute estimates

Inspect checks by date and results by exchange, underlying and expiry. Each simulation uses the last completed close as its reference. Intraday uses the continuation screen. BTST adds the schedule and daily location checks. Scalp checks aligned stock moves and premium momentum on a minute scale. Expiry checks the wall crossing, OI change and directional premium. Dual checks combined premium expansion. No book, fills, spread, external breadth, option Greeks or overnight events are inferred.

The estimated risk is the range of three closing premiums, or the latest absolute change for Scalp. The estimated stop rounds down to the tick and the target rounds up at twice the risk. The decision bar cannot provide its own exit. A gap through a level at the next open does not imply a fill at the stop. Both levels touched inside one bar are ambiguous. Missing minutes censor further evaluation. Dual leg extrema need synchronized observations. A minute cannot verify the five-second Scalp horizon.

## Exact evidence

The CLI reports account archive counts. It never picks new trial settings from later prices. In a trusted backend job call pcr_replay_job.execute(start, end, trials=trials) with pcr_exact_replay.Trial records containing the original owner, account, mode, ordered archive IDs and original typed settings. For a standalone archived trial, pcr_exact_replay.run also accepts a synchronous authorization guard which must raise on loss of permission. No raw market data or client-supplied evidence is accepted by a web endpoint.

- Scalp needs one complete two-token stream capture ID, the original contract, cash_token and rules. Preserve the original scenario and thresholds.
- Other modes need three decision chain IDs followed by later chain IDs, ordered by server availability. Include the original curve_id for futures. Supply original evaluator keyword arguments including now, expiry, rules and forward_method. Replay binds the session policy and selects directional or dual from the mode. BTST also requires its original daily evidence, plan and BTST rules.
- A no_frozen_trial result means no original trial was supplied. A candidate with no observed hit has no confirmed crossing in the supplied observations. Neither establishes that the strategy produced zero signals or that a position stayed inside its levels.

Raw storage remains opt-in under the existing retention controls. Do not reconstruct missing evidence from candles.
