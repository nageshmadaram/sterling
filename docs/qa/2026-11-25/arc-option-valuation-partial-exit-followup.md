# Arc option valuation and partial-exit follow-up — CV-37/38

2026-11-25. Audit-only. Candidate #831 immutable head f8ef31de48c10d2f143691eeb96d9bb4c672e219, unified_engine.py blob aa6a6ef7816d0ebfb5557e20af911307d37229a2. [Source](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py#L341-L435).

## Actual evidence and limits

Executed python /mnt/data/arc-audit-1125-option/probe.py (pandas 2.2.3), output results.txt, exit completed. Four LF-joined exact source excerpts matched character count/FNV-1a before execution: ATR L61–71 373/ddf1d5a0; standing exit L341–367 1310/10c0e670; contract model L368–382 792/6befb0d9; exit leg and position value L405–435 1751/de885973. Harness SHA256 abefd1b24af021180b96e47f31a45969c9687f5f29afb1a26f8cc5d094305d24; stdout SHA256 314908d37b5844c72fdb9ebdd40681cf548b503ef4936e6bf8c195a01cd5ce66. Uses original functions via exec, stub request and fixed mock order fee INR 2, not actual statutory fees, no module import, provider or broker calls. 20 comparisons, 14 passed, 6 failed.

## CV-37 — post-exit ATR dependence (proposed P0 research causality, ARC-RCA-013/015/020)

Engine L510 takes ATR from current row (including its full high/low); L688–690 passes that ATR to liquidation valuation even for known opening stop gaps. L414 option proxy subtracts ATR * theta * max(1, bars since entry). Thus an opening exit can be repriced using strictly later extrema. Futures proxy does not use ATR in P&L.

Fixture: prior 13 bars high 1001 low 999 close 1000; entry price 1000, qty 10, entry index 0; LONG open 995 stop 998, SHORT open 1005 stop 1002, zero slippage, exit index 13. Each pair has identical open and close, prior history and exit, but last bar range open +/-1 vs +/-50; previous close 1000. ATR 2.2857142857142856 vs 9.0. Weekly ATM delta .5 theta .045. Both directions: opening stop unchanged (2 pass), futures gross unchanged -50 (2 pass), option gross -38.3714285714 vs -77.65 (2 fail). Gross difference -39.2785714286 INR per fixture, not actual loss. Current ATR may legitimately be used at a completed-bar observation/mark, but not for an already executed opening exit. Partial leg uses curr_atr as well (L610–612 approximate source context); requires separate timing validation, not an executed partial chronology test. Require causal inputs available at execution event, explicit modeled time-of-fill or conservative uncertainty, consistent ATR provenance, frozen realized legs, authentic option price replay for economic claims. No claim about actual option quote accuracy, actual strategy loss or production reachability.

## Positive partial-exit verification

For LONG/SHORT x futures/weekly ATM option, position qty 10, entry price 1000 and entry fee 2. Partial leg qty 4, favorable underlying move 10, ATR 2 at index 5; remaining qty 6, adverse underlying move 5, ATR 3 at index 13. Each modeled exit order fee 2. Gross/fee aggregation and frozen leg/remainder checks both pass for all 4 combinations (8 pass). Futures gross 10 and total fees 6; options gross -7.33 and total fees 6. Oracle uses separately computed original _exit_leg for remaining quantity, so verifies aggregation and preservation, not independent option-pricing math. No full integrated accounting closure.

## CV-38 — invalid stored exit-leg quantity (proposed P1 conditional risk; ARC-RCA-012/017)

_position_value computes remaining as original qty minus sum of existing exit leg quantities, only rejects remaining <=0. Fixture original qty 10, entry 1000, LONG futures mark 1010, one artificial stored leg gross 0 fee 2. Strict ledger invariants expect corrupt quantities rejected. Negative -1 accepted with gross 110 (remaining 11); zero accepted gross 100; fractional 1.5 accepted gross 85; bool True accepted gross 90. Overfilled 11 and fully exited 10 both correctly refuse further valuation. 2 pass, 4 fail. Normal partial generation uses integral lot-based arithmetic and closed flag; corrupt stored leg reachability not established. This is a defensive validation boundary, not proven over-sell or durable ledger defect. Require strictly positive whole lot-compatible leg quantities, finite monetary values, unique leg identity, aggregate bounds and explicit zero-remainder settlement state; test actual producers and integration before promotion.

## Reconciliation

Prior 203 reported comparisons (109 pass/94 fail or mismatch) not rerun; new 20 (14 pass/6 fail) -> 223 cumulative reported (123 pass/100 fail or mismatch), not application regression or a strategy profitability measure. 38 supplemental CV subcases linked to existing 61 canonical investigation records. No verified closure. Exact combined checkout and runtime, genuine replay, broker evidence, independent review and Arc To-do reconciliation remain unverified. Earlier DNS/CI blockers not retested. No executable repo modifications, risk, broker or deployment changes.
