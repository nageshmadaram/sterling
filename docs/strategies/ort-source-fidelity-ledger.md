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

## Historical evidence capture

Authenticated ORT scans now archive the exact normalized closed OHLC inputs, current nearest-expiry master subset, observed prior-session data, coverage failures and engine version into private content-addressed gzip snapshots under data/ort-evidence/ (or STERLING_ORT_ARCHIVE_DIR). Configure any override outside the repository. Directory must be private (0700); files are created with 0600 permissions, and a 1 GiB free-space reserve is enforced. Default path is gitignored. No automatic deletion or external publication. The archive is scan-driven, not continuous or a backfill for expired instruments; no historical captures have been observed on the user's deployment. Current-session master provenance is not equivalent to a previously archived point-in-time master. Replay may be affected by missing, revised or unavailable data. Integrity is content-digest verification, not proof of exchange authenticity.

Offline use (from backend): python -m app.engines.ort_verify ../data/ort-evidence/<digest>.json.gz --registry ../docs/strategies/ort-reference-cases.json

The verifier carries forward acquisition coverage, reports missing GIFT data, filters registry by market/date, checks the paired strike and expiry, and reports approximate chart timestamp/level differences separately. No exact author alignment claimed.

Five focused evidence tests passed locally in an isolated Python check with the committed archive module (blob 877be48d6a731a79782cea4100139a4c47b16e3c) and test file (ee9df9dbefbe3b5727277bbfa53d550c40acf7fe); the dependency was an extracted subset of the current reference engine (Bar, Contract, parse_bars and constants), not the full Sterling application. Tests were synthetic. Scanner, frontend, historical and integrated runtime remain unverified. No deployment or live execution.

Additional source check: #9615–9617 confirms weekly candle selection and KOD near its target; #9776–9777 discusses weekly/monthly expiry alignment and decay. Neither provides deterministic expiry selection or HTF entry boundary. Do not invent those rules or assume every expiring premium goes to zero.

## Reference v5 — classical, HTF and expiry observations

Source evidence: Noa #143/#453/#709–710: original 1H–5M and four IST manipulation times; #7850–7852: later preference for quarter timing and expiry decay caveats; #3413–3414/#9491/#12503–12507: HTF highs/lows, pair SMT and weekly 1H Model #1. #1162–1163: follow index on expiry, use premiums for execution; #11724–11725: intraday ATM strikes, next-week expiry may serve weekly targets.

Classical: separate 1H/5M model, latest complete hour anchored at 09:15, exact scheduled purge start, 5-point SMT and up to four following 5m candles. Anchor/tolerance/key-level mapping are research choices, not confirmed author geometry. Later intraday quarter engine remains separate. Weekly/monthly context is calendar-period range/open/nonconfirmation observation only, not the author's quarter mapping. Bank Nifty is the HTF comparison for NIFTY/SENSEX; reversed NIFTY comparison for BANKNIFTY is a descriptive interpretation. HTF context uses completed daily history and current synchronized 5m candles; unknown dates, special sessions and missing candles are explicitly incomplete. It is displayed as of the current scan, not attached retroactively to signal timestamps. Optional HTF requests are bounded; ordinary ORT candidates are not filtered by context.

Expiry index-led observation: index TS and GIFT structural nonconfirmation, then index Model #1, paired contract selected at purge close, premium close at confirmation if available. Exact index-led selection remains reconstructed; index invalidation/target are NOT premium levels. No premium stop/target is invented. Next-week reference uses listed next-calendar-week expiry and ATM floor CE/ceiling PE; specific choice among eligible contracts is a research convention. These observations are not entries. Archive preserves HTF inputs and next-week master subset; verifier can replay expiry and weekly contract references. HTF observation evidence is preserved but its standalone reconstruction in the offline verifier is pending.

Six focused test functions added in test_ort_htf_expiry.py; not executed. Local GitHub checkout failed with DNS resolution error, and no Box or user-machine execution was used. No merge, deployment or live execution. Historical author cases remain unverified. Exact OTE/KOD, entry variants, HTF quarter geometry and independent continuous recorder remain outstanding.

## Known-rule completion pass — 10 December 2026

Monday's completed high/low are directional references, not targets (Noa Telegram, 22 November 2026, #12502). The HTF engine records strict breaches separately for spot and its comparison instrument; Monday holidays are not replaced with another weekday. Strict-breach geometry is descriptive, not a confirmed entry rule. The scanner now archives the exact exchange calendar decisions used in HTF computation, including unknown/special sessions. The offline verifier recomputes HTF observations from captured inputs and compares against the recorded observation. Captures without calendar evidence are not replayable for HTF; missing dates and malformed evidence are explicit. A replay match establishes reproducibility, not author fidelity or profitability. Focused tests have been added but not executed in this pass. Commits 93e9de306140ea5989e9a0d20f9d502acbe60007, 6f5a5b57bf40e087c8db5083a490e8a210dcf410, 518b829365f6e4b43779605d2a5c1f4f20b4d31a, e6e07d940b1c32ff017a97b183ea8debbbd7a9bc, e7693faa54c345179b71eb4be6c2533c6fe653ca. No Box, merge, deployment, historical author replay, or live activation. Known-rule implementation still outstanding: cross-index all-TS confirmation, independent continuous recording and integration verification. Exact Model #1 entry selection, OTE and KOD remain research questions.
