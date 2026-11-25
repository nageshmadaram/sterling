# Arc research causality follow-up — CV-28 and CV-29

Date: 2026-11-25. Audit-only. No production implementation, settings, broker actions, merge or deploy.
Main rechecked b535eca9bbcfc840f6f421404b0b447d9b925552; PR #829 open draft; all 13 existing changed paths documentation only before this append. Candidate #831 pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, backend/app/engines/backtest/unified_engine.py blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. [Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L127-L230).

## Executed evidence

Local isolated python probe, pandas 2.2.3. Exact copied source fragments verified by character count/FNV-1a: lines 61–71 ATR 373/ddf1d5a0, 127–163 common preamble 1236/c3cc3346, 181–230 Adaptive Edge branch 2555/da00d869 (line slices joined by LF). Wrapper inserts inert if False/pass solely to attach original elif, then original fillna return. No full module import, no broker, no real market data.
Probe SHA-256 9297771770b42bcdc555ffd3034b8feada949761144da0ba5462551fdb3fd745; stdout SHA-256 98a10b332ab4dadf4e11a580c63b606edf5af9cdec1a028254a904761510089e.

Fixtures: n-1 flat OHLC bars (100,101,99,100), then long (100,113,98,112) or short (100,102,87,88); volume uniform 0 or 100. Append (prior close, prior close+1, prior close-1, prior close, chosen volume). No timestamps, uses original date fallback and toxic-window default. Compare entire selected-side original prefix to extended result restricted to that prefix; print original last signal. Test V1 and V2 separately.
 
| Version | Side | 21 bars zero -> positive future vol | zero control | positive control | 14->15 zero-volume warmup |
|---|---|---|---|---|---|
| V1 | Long | True->True PASS | PASS | PASS | False->True FAIL |
| V1 | Short | True->False FAIL | PASS | PASS | False->True FAIL |
| V2 | Long | True->True PASS | PASS | PASS | False->True FAIL |
| V2 | Short | True->False FAIL | PASS | PASS | False->True FAIL |

16 comparisons, 10 pass, 6 fail; all eight controls pass. Not full application regression. Prior 89 reported comparisons (50 pass,39 fail/mismatch) not rerun; cumulative reported 105 (60 pass,45 fail/mismatch). Not 105 independent defects or a strategy success rate.

### CV-28 — asymmetric noncausal VWAP, proposed P0 subcase

Shared has_vol uses any() across whole tape (L144), changing prior VWAP from EMA proxy to cumulative price-volume divided by cumulative volume + epsilon (L154–163). Prior zero-volume observations yield VWAP zero after appending one positive-volume future observation. Positive-price short condition close < vwap becomes false; long stays true for tested fixture. Both Adaptive Edge surrogate versions exhibit reproduced loss of an earlier short signal. Same causal family as CV-26, not new independent root count. Related ARC-RCA-007/019/020; economic effect not measured. Require explicit provider capability and missing-volume policy, causal per-bar eligibility, undefined VWAP treated explicitly (never zero as evidence), stable prefixes across valid data/volume/date boundaries. Compare both directions/version and explicit unavailable volume cases.

### CV-29 — global warm-up boundary noncausality, proposed P0 subcase

L138–139 global n < 15 returns all false; once n reaches 15, rolling min_periods=5 and unmasked prior outputs allow signals before 15 observations. In all four tested version/side combinations bar 14 changes from false to true. Require per-bar warm-up masks based on observations actually available at signal time; distinguish insufficient history from valid no-signal; prove prefix invariance from 1 bar to full tape and consistent handling of intentional pre-roll. Related ARC-RCA-007/019/020. Full-engine caller may supply a fixed pre-roll that reduces reachability; not established. No actual live strategy execution failure or realized loss inferred.

## Scope and blockers

61 canonical records unchanged, 29 supplemental CV subcases including this follow-up. Existing 45 source assessments not live lanes. No gate closure; no G0–G9 fully verified. Exact local git ls-remote retried, exit 128 Could not resolve host github.com; connector source accessible. No full integrated regression, authenticated runtime, actual Arc To-do readback or genuine corrected historical replay. Keep prior implementation candidates untouched and preserve their failed workflow evidence; prior workflow logs not re-fetched here. Do not merge or deploy.
