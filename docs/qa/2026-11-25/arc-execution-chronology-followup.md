# Arc execution chronology follow-up — CV-32/33

2026-11-25. Audit only. Candidate #831 pinned f8ef31de48c10d2f143691eeb96d9bb4c672e219, unified_engine.py blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. [Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py). PR #829 remains draft.

## Reproducibility and limits
Reran python probe.py using pandas 2.2.3 in /mnt/data/arc-audit-1125-chronology. Exact source fragments matched current remote character count/FNV-1a: L516–560 fill 2352/684724db; L730–765 signal 1788/92155b79; L670–677 reversal 426/baf2f16f; L505 timestamp 43/d57b90bf. Harness SHA256 f6c7478b90e6a7a0d06cd74aa9e4193e5a6529555a39dd062e12897a92f9e33c; stdout SHA256 f4a38d8f3512d9c42c813c9b3044ee97f9132074ec99f281cb7f6b3bdba2a2ca. Source fragments executed via dedent/exec; stub lot size=1, zero fees, futures basis=fill, manual SL=5 TP=10, bar price=100, slippage=1; controlled signal booleans and IST-aware timestamps. Not a full engine import, provider replay or actual market execution. Acceptance policy for missing bars and overnight expiry is proposed and requires explicit validation.

## CV-32 — stale pending entry (proposed P0 subcase; ARC-RCA-015/020/059)
L730–765 schedules pending entry based on current signal and time; pending record has direction, signal_time, stop_dist, target_dist but no explicit session or expiry. L516–560 consumes it on next supplied row, validates funding/qty/price but no timestamp/session/cutoff eligibility. Tested each direction separately, 5m open-labelled fixtures, cutoff 14:45, current entry restriction 13:45.
| Scenario (IST) | Signal -> candidate fill | Expected entry under proposed intraday policy | Observed | Comparisons |
|---|---|---|---|---|
| Contiguous | 10:00 -> 10:05 | yes | yes | 2 pass |
| Capital 1 | 10:00 -> 10:05 | no | no | 2 pass |
| Signal blocked | 13:45 -> 13:50 | no | no | 2 pass |
| After cutoff | 13:40 -> 14:50 | no | yes | 2 fail |
| Next session | 24 Nov 13:40 -> 25 Nov 09:15 | no | yes | 2 fail |
| Six missing 5m bars | 10:00 -> 10:35 | no | yes | 2 fail |
| Duplicate timestamp | 10:00 -> 10:00 | no | yes | 2 fail |
14 comparisons, 6 pass, 8 fail. Next-session, post-cutoff, duplicate-timestamp and long-gap acceptance of stale pending entries reproduced at isolated signal/fill boundaries. Full provider loader may reject duplicate timestamps or missing candles; actual reachability unknown. Do not infer live exposure. Require explicit closed observation time, next eligible execution interval, session ID, signal TTL and strategy-specific overnight permission; revalidate at fill, typed expiry/rejection separate from insufficient funding; test calendar, gaps, duplicate/out-of-order bars and interval boundaries; preserve lawful exit paths.

## CV-33 — signal reversal execution chronology (proposed P0 subcase; ARC-RCA-015/020)
L670–677 reads same row opposite signal and executes close +/- slippage; L505 records row label. Entries explicitly use next-bar open. Test uses an open-labelled 5m candle at 10:00, signal observable 10:05, close 100 and no standing exit.
| Side | Opposite signal | Expected immediate exit under next-eligible-open policy | Actual | Result |
|---|---|---|---|---|
| LONG | false | none | none | PASS |
| LONG | true | none | 99 | FAIL |
| SHORT | false | none | none | PASS |
| SHORT | true | none | 101 | FAIL |
4 comparisons, 2 pass, 2 fail. With hypothetical adverse next opens 90/110, proposed exit prices 89/111 differ by 10 points per unit. Not actual loss or aggregate P&L estimate. Current row timestamp 10:00 is not observation time for an open-labelled bar. If a provider supplies close labels, timestamp impact differs; if execution at close is justified by pre-close order submission or observed executable quote, require explicit evidence rather than a generic assumed next-open rule. Define decision/submit/fill timestamps, consistent causality for entry and signal-driven reduction, adverse gap policy and priority of standing protection, scheduled and forced exits. No actual broker action.

## Totals and remaining barriers
18 new targeted comparisons (8 pass,10 fail). Prior 129 reported (74 pass,55 fail/mismatch) not rerun; cumulative 147 reported (82 pass,65 fail/mismatch). 33 supplemental CV subcases, 61 canonical records unchanged. No independent root-count inflation, no defect closure, no fully verified G0–G9 gate. Exact integrated tests, authenticated runtime, Arc To-do, genuine market replay, actual economic impact and independent evidence remain unavailable/unverified. No production, risk, broker or deployment mutation. Prior DNS/CI evidence not retested.
