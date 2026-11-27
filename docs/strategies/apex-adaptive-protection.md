# Apex adaptive profit-protection experiments

Research-only scenarios now accept a bounded rolling mean absolute bid-move
proxy, spread multiplier, minimum trail and maximum trail. They can also
request a desired protection floor corresponding to one net premium point
after the modeled per-trade costs and adverse exit price adjustment. The
floor is requested only when feasible below the observed executable bid.
A subsequent delayed exit can realize less than that floor or a loss.

Both switches default off, preserving fixed-distance and immediate-target
baselines. The same scenario compiler is used by per-signal, probability-gate
and portfolio comparisons. The adaptive configuration is available to the paper worker via explicit server settings; broker orders remain unavailable. It is not an annualized volatility
estimate and has not been optimized or validated against market evidence.
Choose parameters before holdout evaluation; never fit to the reported
holdout. Existing stop monotonicity and time/failure exits retain priority.


## Paper configuration

Set these optional keys inside the existing server-side `settings` object,
using a new research experiment ID when changing parameters:

```json
{
  "immediate_target": false,
  "protect_net_point": true,
  "volatility_trail": {
    "window": 8,
    "move_multiplier": "2",
    "spread_multiplier": "2",
    "max_distance": "3"
  }
}
```

These are illustrative, uncalibrated settings, not recommended parameters.
The existing trail_distance is the minimum and must not exceed max_distance.
Omit both new keys to retain previous exit-policy behavior. The runtime
and reconstructed paths parse the same settings. A rejected capture frame
now interrupts paper exposure rather than permitting simulated fills from
untrusted data. This conservative rule may halt the worker on data gaps,
including around the entry-window cutoff. The dashboard reports the policy
and observed rejection/terminal reason counts. No live order authority.
