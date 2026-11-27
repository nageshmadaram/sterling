# Apex momentum-exhaustion experiment

The existing velocity and underlying-direction baseline remains unchanged
unless the operator explicitly adds a positive finite `max_deceleration`
inside the server-side `settings.rules` object. Units are option premium
points per second squared. The veto activates when observed acceleration
is strictly below the negative threshold, even while velocity remains
positive. It applies at entry and during subsequent continuation checks,
including independent replay. The runtime reports entry and held-observation
exhaustion counts separately; a continuation failure still follows modeled
exit latency and may lose money.

This is a configurable research hypothesis, not a calibrated reversal model.
The three-observation acceleration estimator is sensitive to quote timing
and market noise. No threshold is recommended or enabled by default. Change
the experiment ID when changing rules. Evaluate on separate historical
sessions and forward paper data before adopting any policy. No live orders.
