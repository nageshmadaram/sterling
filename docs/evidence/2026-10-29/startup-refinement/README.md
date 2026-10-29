# Startup execution evidence — 29 October 2026

See [the detailed report](../../../qa/2026-10-29/STARTUP_BEFORE_AFTER_REPORT.md) and [screen register](../../../qa/2026-10-29/SCREEN_INVENTORY.md).

`completed/` is the authoritative final verification: 2,566 frontend tests, 54 media browser journeys, 35 backend access/CSP tests, production build, 32 controlled starts, public header-cycle switches including Kite, immediate first choices, direct cold/repeat page loads, security checks and the operator’s phone-loader confirmation. Its source-hashes.json identifies the application sources. Timings include both passing and missed budgets; the report distinguishes them.

`before/`, `after/` and `final/` retain earlier 32-start batches and screenshots. Their summaries/logs describe those stages only. Earlier “final” names predate the phone’s repeat-loader report; they do not supersede `completed/`. No historical receipt is overwritten. The final folder names are chronology, not certification of every phone/media/UI requirement.

The controlled API adds 80ms per request and blocks external traffic; the baseline adds 500ms before aborting the old blocking Telegram dependency. Public receipts use the real origin and actual authenticated reads/admission; other writes are blocked or local preference fixtures. Stream timing and physical-phone measurements are separate. No orders or push notifications were sent.

Private session files, tokens, trace ZIPs and databases are excluded. SHA256SUMS covers every retained evidence file except itself.
