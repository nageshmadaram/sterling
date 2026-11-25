# Arc Adaptive Edge parameter validation and cutoff — CV-55/56

2026-11-25. Audit only. Candidate #831 pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, engine blob aa6a6ef7816d0ebfb5557e20af911307d37229a2, request schema cc5e754def2e19f0c8ee7f80472aba1aef85397c. No executable repo changes.

## Executed evidence

Actual local Python probe /mnt/data/arc-param-cutoff-audit/probe.py, pandas 2.2.3 and Pydantic 2.13.5. Verified source fingerprints against fresh connector reads: engine L61–71 373/ddf1d5a0, L127–163 1236/c3cc3346, L181–230 2555/da00d869, L730–735 249/075b71f4; schema L1–64 3797/9de0661c. Original request class and Adaptive Edge branch executed with inert preceding if False/pass and original return; other strategy branches not included. Original entry restriction predicate executed separately. No full engine import, market replay, or API. Harness made self-contained and rerun; SHA256 97d13164b5132639b174bf75f3141909a0d8271f030d68202ca6361e60cda1ed, stdout a4d13d9721647bb9caa864110da24dfb0f92822530b375333ec9c9757a6884e6. Two runs reproduced counts; count once. 20 new comparisons: 9 pass,11 fail under proposed strict contracts.

## CV-55 — Adaptive Edge hyperparameters are not domain validated (proposed P1; ARC-RCA-007/019/024/059)

[Engine](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L181-L230). Request strategy_params is Dict[str,Any]; branch casts surge multipliers and min_body_ratio with float and ignores unrecognized keys. Fixture 20 flat OHLCV bars (100,101,99,100,100), last (100,113,98,112,100), 5m IST timestamps starting 10:00 Nov 24. Proposed contract finite strictly positive multipliers, body ratio [0,1], no Boolean substitution, reject unrecognized keys for chosen strategy/version. Actual:
| Case | Expected | Actual | Last long |
|---|---|---|---|
| Default | accept | accept | true |
| finite explicit 2/1.5/.8 | accept | accept | true |
| body ratio 0 | accept | accept | true |
| body ratio 1 | accept | accept | false |
| volume multiplier -1 | reject | accept | true |
| ATR multiplier 0 | reject | accept | true |
| body ratio -.5 | reject | accept | true |
| body ratio 1.1 | reject | accept | false |
| body ratio NaN | reject | accept | false |
| ATR multiplier infinity | reject | accept | false |
| body ratio True | reject | accept | false |
| typo min_body_rato=.95 | reject | accept | true |

4 pass/8 fail. NaN/inf were Python values; transport not verified. Some values could intentionally disable a filter under an explicit documented policy; no such contract established for this branch. This demonstrates silent invalid configuration acceptance, not that every value causes a different signal or actual user loss. Require strategy-version-specific typed parameter schema, explicit filter toggles, rejection of unrecognized keys or separately documented metadata, report effective immutable configuration; verify valid edge boundaries and negative cases.

## CV-56 — entry window ignores configured cutoff minute (proposed P1; ARC-RCA-015/020/059; extends CV-30/32)

[Entry restriction](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L730-L735), [exit restriction](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L661-L668). Entry predicate checks cutoff hour minus one and literal minute 45; exit uses configured hour and minute. For any exit minute in hour 15, entry signal restriction remains 14:45. Proposed invariant fixed 30-minute lead matches default 15:15/14:45, but no approved lead-time policy established. Eight boundary checks (one minute before and at proposed boundary), IST timestamps:
| Exit | Proposed boundary | Actual | Pass/fail |
|---|---|---|---|
| 15:00 | 14:30 | 14:45 | 1/1 |
| 15:15 | 14:45 | 14:45 | 2/0 |
| 15:30 | 15:00 | 14:45 | 1/1 |
| 15:59 | 15:29 | 14:45 | 1/1 |

5 pass/3 fail. 15:59 is schema-permitted but beyond assumed regular session, used only to test arithmetic, not valid trade schedule. Source fact: exit minute never read by entry predicate. Actual configured policy might intentionally fix entry boundary; if so expose that explicitly and validate coherent session. Require explicit session calendar and approved entry deadline contract (absolute or relative lead), enforce signal and next-fill boundaries separately, test nondefault minute and edge-of-session cases. No actual orders or full engine reachability verified.

## Reconciliation

Prior 313 distinct reported targeted comparisons (180 pass/133 fail or mismatch) not rerun; 20 new (9 pass/11 fail) -> 333 cumulative reported (189 pass/144 fail or mismatch). 56 supplementary subcases mapped to unchanged 61 canonical records, zero verified closures and 0/10 gates. Previous exact checkout DNS, CI logs and cloud wallet blockers not retested. Full integrated verification, real data, authenticated runtime and Arc To-do persistence remain unverified. No production changes or new independent defect-count inflation.
