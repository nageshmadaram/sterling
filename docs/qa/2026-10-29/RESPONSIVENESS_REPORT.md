# Sterling responsiveness corrections — 29 October 2026

## Result and scope

The user reported slow switching, scrolling and tapping across mobile and desktop, after the earlier loader fix. This pass profiles and reduces CPU/rendering work rather than treating the absence of a loader as proof of speed.

Published application source: `a0b092e1746cef74ba713f66c33bf67ea1f4c477`. Full frontend suite: **2,573 passed / 286 files**. Media verification: **54 existing browser journeys plus two new hidden-catalogue cancellation/resume cases passed**. Production TypeScript/Vite build passed.

The shared table-formatting benchmark is **21.5× faster** in the final repeat: median **1418 ms → 66 ms** for 3,000 synthetic rows × six formatting calls. The earlier same-process repeat was 778 → 37 ms (20.9×). Absolute time varies with host load; this is a CPU microbenchmark, not a claim that the entire app or a phone became 21× faster.

## Measured causes and changes

| Cause | Correction | Verification |
|---|---|---|
| A locale number formatter was effectively constructed per price/money/P&L cell | Reuse bounded formatter instances by precision; every new price is still formatted immediately | Exact parity across numeric strings, negative/rounded zero, missing values, several precisions and invalid inputs; constructor-count regression test |
| Date/time formatter construction in signal rows, IST-day classification, Snapback history and EMA setup evidence | Reuse formatters with the same locale/time-zone/output fields | Existing board/adapter tests, IST midnight boundary regression, repeated setup-context timestamp parity |
| Every strategy-readiness query poll constructed a new context value | Notify strategy consumers only when day, replay/history readiness or a stage changes | Consumer render count remains unchanged for timestamp-only polls; real error transitions still propagate |
| Ticker sizing read scroll width, client width and computed styles synchronously | Modern browsers use supplied ResizeObserver dimensions for initial and later measurements; legacy browsers retain the fallback | Tests throw on forbidden width reads, exercise overflow/fit transitions and preserve ticker settings/mobile behavior |
| Unused Radio/TV booted immediately even while opening Kite/home | Standby warming runs only after 2.5 seconds without interaction on a media page and an idle callback | No unused player mounts on fresh Kite/administration; visited players retain their DOM |
| Hidden media catalogue requests and parsing could continue after a workspace switch | Pause/resume Radio with loaded records and source offsets intact; abort TV fetch/parsing and continue cached sources when selected again | Both actual opaque-frame browser cases abort a pending request, resume and expose the new station/channel |
| Radio recomputed each category total separately for three chip bars | Compute each category once per recount | Full media category/count journeys and 50,000-station catalogue unit coverage remain passing |
| Rewriting unchanged local preferences created outbox/network work | Skip identical values and absent-key removals | 100 repeated no-op updates produce no preference PATCH; a real change still saves |

No live prices, strategy eligibility, signal evidence, sources or permission checks were removed to obtain these improvements. No backend restart, orders, notifications or other external messages were sent.

## Browser profiling

The baseline and intermediate diagnostic cover Radio, TV, Kite and administration at 393px and 1440px. They use actual authorized API reads, allow external catalogue/artwork GETs, block media streams, and block non-admission writes (preference responses are fulfilled locally). The top-page renderer uses 4× CPU throttling. These are observations across live data/network/host load, not a controlled physical-device benchmark.

Before the change, fresh Kite also initialized two unused player frames plus their blank embed frame. The recorded offscreen media documents contained about **3,459 DOM elements**. The intermediate repeat has **zero unused media frames** on fresh Kite at both widths. Already-visited media can remain cached for fast return switches; its catalogue work pauses when hidden.

CPU samples identified shared formatting and setup date conversion among the largest JavaScript self-time entries. Follow-up samples exposed the ticker's initial forced layout after the recurring reads were removed; the final refinement removes that initial synchronous read on browsers supporting ResizeObserver. Raw hotspot lists are retained for each phase. Ordinary browser rendering/layout remains real work; eliminating one hotspot does not certify zero stalls everywhere.

The intermediate `after.json` precedes the last day-formatting, readiness-context and initial-ticker refinements. It is retained as an intermediate diagnostic, **not** relabeled as final eight-page timing proof. `kite-hotspots-published.json` is the CPU sample after the final product changes.

## Navigation and controls

The public header-cycle regression still keeps the same Radio/TV frames, pauses inactive audio, preserves mobile Back and records zero full-page masks. Prepared media switches in that run ranged from **79 to 354 ms**. This measures UI navigation after preparation, not first broadcaster audio/video or a physical phone.

Standby work no longer starts while the user is tapping/scrolling in another workspace. A never-visited media workspace opened from Kite can load on demand; avoiding background work is deliberate. Prepared return switches retain the earlier loader safeguard.

## Validation receipts

- `frontend-published.log`: 2,573 passing frontend tests across 286 files, after all product changes.
- `media-suite.log`: 54 existing media cases and the new Radio case pass; the first TV test attempt had a test-fixture assignment to a constant.
- `catalogue-tests.log`: both new Radio/TV cases pass after correcting that fixture to clear the cache object in place; no application workaround was used.
- `ticker-initial-layout-tests.log`: 13 focused ticker checks pass, including a getter that throws if initial/observer sizing forces a width read.
- `remaining-hotspots-tests.log`: 19 targeted readiness/EMA checks pass.
- `build-published.log`: production build passes.
- `formatter-benchmark.json` and log: three before/after CPU trials and exact output parity.
- Public profiler and switch receipts: no credentials, data-bearing traces or temporary databases are committed.

## Remaining limits

Final phone/desktop perception of this responsiveness release is awaiting the operator's answer. The previous phone confirmation only establishes that the full-page loader was removed; it does not certify this CPU pass. All-page real-device responsiveness is not marked certified here.

Cold public network downloads, media buffering, remote catalogue speed and device GPU/CPU limits remain distinct from interaction CPU work. The earlier universal 1–2-second cold-open budget is still not fully met. A complete redesigned UI and its page-by-page visual audit remain the separately recorded later branch task.

[Execution evidence](../../evidence/2026-10-29/responsiveness/README.md) · [Earlier startup report](STARTUP_BEFORE_AFTER_REPORT.md)
