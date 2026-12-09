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
| Reverse Model #1 after target | #9815 | Independent fixed-range and reverse Model #1 observation policies implemented in ort_management.py; mirrored reverse geometry remains a research reconstruction. |

Supporting sources, not Noa-authored rules:
- ICT OTE Primer transcript: https://info.quagmyre.com/xwiki/bin/view/Forex/The-Inner-Circle-Trader/srt/ICT-Market-Maker-Primer-Course-18-OTE-Primer-Intro-To-ICT-Optimal-Trade-Entry-srt/ — 62/70.5/79% reference levels.
- Sham, 14 Sep 2024: https://en.rattibha.com/thread/1834858387064111187 — late CRT counter-move / Turtle Soup and optional OB confirmation.
- CoreModel August performance.pdf pp.5,7: separate EUR/USD M15 examples with second OTE entry. Not imported as Indian time rules.

Historical reference case (not a replay): 24 July 2026, NIFTY 23650 CE and 23700 PE, both 28 July expiry, 5m. Index SMT, CE TS, PE SMT, adjacent-quarter SSMT, approximate sweep 11:10 IST. See ort-reference-cases.json. Screenshots are not broker fills.

Unresolved: original chart images attached to Telegram #3135, #9566–9568, #8741's associated discussion, #8684, and #12293–12302. X profile and direct tweet #6213 could not be retrieved in this audit. Scanned CRT book has damaged streams and no text layer; not claimed fully reviewed. No exact author entry choice, OTE size cutoff, KOD pivot geometry, or actual fills are inferred from missing material. Historical replay requires actual expired-contract candles and a date-effective master. Do not count synthetic tests or chart annotation matches as complete historical fidelity.

Implementation: ort_reference.py, ort_continuation.py, ort_management.py, OrtBoard.tsx, test_ort_reference.py, test_ort_management.py. Seven management tests passed in an isolated Python environment using files matching the GitHub blob hashes ae4baa0e2d10f37c823505383abc13ca38b972c6 and c862ab25faac1d08e43680e46519c9c689dc44f5. Full strategy integration, frontend build and historical replay remain unverified. All continuation output is explicitly research-only. No live activation or deployment.

## Reference v4 additions

Noa #7566/#11037: range-completion profit-taking; #9815: alternative hold until reverse Model #1; #5388/#5450/#5454/#8921: other-pair completion calls for renewed attention to SMT. The fixed range and reverse observations are independent; missing correlated bars make reverse status unknown, and same-bar stop/target touches remain unordered. Noa #8684/#8612/#8741 distinguish entry geometry, but selection boundaries remain unknown. Record purge and confirmation OHLC, per-pair closing timestamps, and explicitly provisional last-confirmation-close entry reference. Expiry-day context is flagged based on actual contract expiry, not a new trade filter. Noa #709/#1162/#1163 warn that expiry-day premium behavior may require index-led analysis; that separate rule is not implemented as an authoritative entry algorithm. No execution, fills or profitability claims.
