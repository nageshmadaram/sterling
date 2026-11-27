# Apex adaptive profit-protection experiments

Research-only scenarios now accept a bounded rolling mean absolute bid-move
proxy, spread multiplier, minimum trail and maximum trail. They can also
request a desired protection floor corresponding to one net premium point
after the modeled per-trade costs and adverse exit price adjustment. The
floor is requested only when feasible below the observed executable bid.
A subsequent delayed exit can realize less than that floor or a loss.

Both switches default off, preserving fixed-distance and immediate-target
baselines. The same scenario compiler is used by per-signal, probability-gate
and portfolio comparisons. The adaptive configuration is not wired into the
live paper worker or broker orders. It is not an annualized volatility
estimate and has not been optimized or validated against market evidence.
Choose parameters before holdout evaluation; never fit to the reported
holdout. Existing stop monotonicity and time/failure exits retain priority.
