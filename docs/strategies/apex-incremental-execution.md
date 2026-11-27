# Apex incremental paper execution

The paper worker, batch replay and portfolio resolution now share one
incremental execution state machine. Each quote is evaluated once per path;
the rolling adaptive window is bounded by 65 bids. Prior runtime replay
processed a growing prefix on each tick (quadratic cumulative work). The new
transition work is linear in quote count for a fixed window, excluding
separate feature extraction, journaling and terminal first-passage labeling.
The portfolio adapter no longer binary-searches replay prefixes.

The dashboard exposes entry-pending, open and exit-pending paper positions,
observed bid/high water, desired stop, target, distance and optional
cost-aware floor. These are simulated state, not actual orders or fills.
The in-memory path tape is still retained for terminal observation labels.
Restart recovery still fails closed and does not restore live positions.
No performance benchmark or real-market economic result is implied.
