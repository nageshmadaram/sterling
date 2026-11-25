# Arc owner-scoped historical replay continuation

25 November 2026. Implementation on isolated branch, stacked on #834 at 63af869d29e4e6e1b2cb793c782f04c7202e92bc. #835 at 145f1833cea9920457643605516a120706308305 and #836 at 28bf3d449c0afdfa04a7892a3289c648e283337f overlap but are not identical. #835 has Kite session/window checks but uses ambient app-state Kite and default TrueData credentials, so its endpoint cannot be copied wholesale onto owner-scoped #834. No other candidate merged or closed.

## Implemented
- CV-51, CV-34 boundary work: capture one IST as-of per request, use actual request bounds for response validation, and preserve owner-specific Kite and TrueData lookup and refusal of unverified TrueData index identity.
- Strict OHLCV, reject booleans, date-only intraday timestamps, stale/future and duplicate data. Kite interval grid and session/calendar checks use existing market-hours policy; filter incomplete current Kite bars. Daily Kite date/open labels supported, duplicate daily dates rejected.
- Preserve TrueData stock route with window/numeric validation only: bar label/closure and exact provider identity not independently established. Do not claim full TrueData coverage.
- Correct existing API fixture to two regular sessions and freeze the synthetic clock. Add regression cases for wrong windows.
- No complete requested-period coverage guarantee, no synthetic market-data fallback, no production or broker writes.

## Evidence
Actual Python 3.13.5 / pytest 9.0.2 / FastAPI 0.128.2:
- `python -m pytest -q test_replay_history.py` -> 18 passed, isolated calendar stub.
- `python -m pytest -q test_replay_history.py test_loader_slice.py` -> 26 passed (18 validator plus 8 loader checks), same isolated calendar stub, mock provider/identity seams, no real credentials. Complete new loader excerpt from committed endpoint lines 188–300 matches remote LF-joined length 5491/FNV-1a 0e471e8c before executing. Provider request bounds, owner selection, simulation owner and refusal cases exercised. Full FastAPI app, actual calendar imports, dependency resolution and API tests not executed.
- Module Git blob 7113aac06bb8d756de1402d75128ebbecea75f47 and test Git blob 1537d14c88e537e590d70199e808ea5b7e5740f5 match local tested files. Endpoint blob 6b40a854dc3d93d204a7961cbb20052b729ae0a5, API fixture blob 633b1d873a0814f4cf19d904f1257d1a403268cc verified by readback. Earlier connector endpoint update failed internally and readback proved unchanged before retry; successful new endpoint was then verified.
- Local artifacts in /mnt/data/arc-history-continuation, not committed. Test fixture provider and calendar decisions are synthetic. No new canonical closure count, no full regression or genuine historical replay.

## Remaining
Existing repository calendar verified-year policy currently covers 2026 only; Kite history outside verified years now fails closed. Daily and intraday label policy follows open-labelled Kite assumption, special sessions and security-specific closing auction policy require actual provider/calendar evidence. TrueData time-label semantics, full coverage, authentic data, exact integrated regression, signed ledger/recovery and cross-candidate semantic reconciliation remain open. No economic claims. Prior environment and CI blockers not retested. Continue remaining implementation on isolated branches only; no live activation or production release.

Tracking: reuse existing pending Arc implementation tracking records. Authenticated live tracker not accessed; no new fabricated ID.
