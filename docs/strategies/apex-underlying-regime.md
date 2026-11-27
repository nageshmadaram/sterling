# Apex optional underlying regime filter

Server setting settings.regime is optional (omit or null to disable).
The exact object fields are window (3–64 paired observations),
min_span_ms, max_span_ms (up to 60,000), min_return, min_efficiency,
max_travel. Returns are fractional rather than percent. No calibrated
defaults are supplied. Classifies using the latest bounded window of
causally paired underlying prices for the particular option contract.
It is not index breadth, a market-wide regime or a prediction.

Net return = endpoint change / initial underlying price.
Travel = total absolute price variation / initial price.
Efficiency = absolute endpoint change / total absolute price variation.
Excess travel is VOLATILE; inadequate movement or efficiency is RANGE;
otherwise the sign yields UPTREND or DOWNTREND. Missing history,
staleness, gaps or insufficient span produce UNAVAILABLE. Only matching
directional trends permit entry when enabled. No change to exit rules
or the three-observation momentum calculation. Ranking and episodes
use the same eligibility in runtime and replay. Original signal replay
must reproduce recorded regime evidence. A changed setting requires
a separate experiment ID. This is a heuristic requiring predeclared
research comparison, not evidence of improved trading performance.
