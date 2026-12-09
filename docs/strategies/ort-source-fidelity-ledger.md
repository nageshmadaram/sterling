# ORT source-fidelity ledger — 10 December 2026

Scope: Indian ORT, signal/reference observations only. No order placement.
Sources: supplied Telegram export (12,117 records; 5,568 Noa messages), original ORT PDF, NOA Trading Insight, September workbook, and supporting CRT/ICT material.

| Rule | Primary evidence | Implementation / uncertainty |
|---|---|---|
| Model #1 purge differs from original tap | Telegram #6203–6210 | Preserve sweep and later purge separately; adverse candle and 20-minute search are operational interpretations. |
| Inside purge needs preceding body | #8155, #10036 | Both body boundaries considered when purge closes within previous candle range. Exact inclusivity remains a research interpretation. |
| Model #1 is confirmed by body close | #7199, #7236–7238, #12297 | Closed candles only; exact directional body/wick/open variants in #8741 and #8684 still unresolved. |
| Avoid >5-candle Model #1 | #4717 | Current search allows purge plus four following candles. |
| Delayed pair closes | #11619 | Wait for the last of primary, opposite and index confirmations; record each timestamp. |
| Imperfect Model #1 with two SMT | #11620, #12489 | Separate exception candidate; index non-confirmation is currently structural, not a calibrated second premium threshold. |
| SMT measured on matching purge timestamps | #11673–11677, #6203–6210 | Match corresponding candle timestamps; primary reference extreme determines earlier anchor. Earliest equal-low anchor and conservative range gap are research decisions. |
| OTE for oversized Model #1 | #8741 | Observed retracement using frozen formation anchors; size threshold and exact Noa retracement ratios unavailable. |
| KOD near HTF target | #9615, #3135, #9568 | Supporting CRT continuation observation after midpoint and confirmed internal swing; not proof of final pullback or Noa-specific entry. |
| Reverse Model #1 after target | #9815 | Author describes an exit/hold alternative; not yet wired as a separate execution/management model. |

Supporting sources, not Noa-authored rules:
- ICT OTE Primer transcript: https://info.quagmyre.com/xwiki/bin/view/Forex/The-Inner-Circle-Trader/srt/ICT-Market-Maker-Primer-Course-18-OTE-Primer-Intro-To-ICT-Optimal-Trade-Entry-srt/ — 62/70.5/79% reference levels.
- Sham, 14 Sep 2024: https://en.rattibha.com/thread/1834858387064111187 — late CRT counter-move / Turtle Soup and optional OB confirmation.
- CoreModel August performance.pdf pp.5,7: separate EUR/USD M15 examples with second OTE entry. Not imported as Indian time rules.

Historical reference case (not a replay): 24 July 2026, NIFTY 23650 CE and 23700 PE, both 28 July expiry, 5m. Index SMT, CE TS, PE SMT, adjacent-quarter SSMT, approximate sweep 11:10 IST. See ort-reference-cases.json. Screenshots are not broker fills.

Unresolved: original chart images attached to Telegram #3135, #9566–9568, #8741's associated discussion, #8684, and #12293–12302. X profile and direct tweet #6213 could not be retrieved in this audit. Scanned CRT book has damaged streams and no text layer; not claimed fully reviewed. No exact author entry choice, OTE size cutoff, KOD pivot geometry, or actual fills are inferred from missing material. Historical replay requires actual expired-contract candles and a date-effective master. Do not count synthetic tests or chart annotation matches as complete historical fidelity.

Implementation: ort_reference.py, ort_continuation.py, OrtBoard.tsx, test_ort_reference.py. Focused test functions were added; execution/build not established. All continuation output is explicitly research-only. No live activation or deployment.
