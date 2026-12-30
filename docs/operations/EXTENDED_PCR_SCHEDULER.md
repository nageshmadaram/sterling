# Automatic Extended PCR board

The common ScanScheduler runs single-process, account-scoped sweeps. Extended
PCR is its first adapter. The existing manual runner, other strategies and
the separate saved-plan engine keep their own timings. A planned PCR job
and a market-board sweep cannot start on top of each other.

## Operation

The signed-in live book renews a lease every minute when Extended PCR is
selected and the verified session is open. The All and Intraday boards also
renew while displaying results. A user can move to another live-book page.
No scans run solely from possession of broker credentials. An idle client
loses the lease after at most 180 seconds. Logout, expired session, active
account changes and lost permissions block subsequent reads.

The account's existing STERLING_PCR_UNIVERSE_SCAN_GRANTS entry requires
auto_board set to true, in addition to full transient board permissions.
Omission disables scheduled acquisition. Do not broaden grants on other
accounts. Changing credentials or filters starts a fresh basket.

One sweep takes three Kite observations spaced 35 seconds after each
preceding read finishes. The next sweep begins 35 seconds after completion.
Provider errors use a bounded retry delay. Only completed results are
returned. The previous completed sweep remains available while refreshing
for up to five minutes, with each quote marked expired after 30 seconds.
Research only. The live board is transient. The separately authorized daily
history below stores compact candidates only. No raw quote archive, new
subscription or order submission.

Pause is account-wide for the IST day in this server process. Resume clears
it. A backend restart clears in-memory pauses and results. Disable the
account flag for a lasting stop. The scheduler is process-local, so separate
worker processes would require coordinated ownership before scaling out.

## Daily signal history

The optional board_history policy on one universe grant is independent of
the legacy signal_history permission. Its required fields use the existing
pcr_scan_history.valid_policy storage controls. The full market board saves
confirmed continuation candidates at the end of the third observation,
including while the signed-in user is on another screen. Wait, incomplete,
excluded and single-symbol experimental results are outside this ledger.

The application uses the account and owner from the verified session and
checks the active broker account, MFA and token version in the write transaction.
The pcr_board_signals table is created on the first candidate write. The
unique key includes account, owner, venue, option symbol and signal timestamp.
Only contract identity, instrument class, direction, IST day, timestamp and
entry references are saved. There are no orders, raw books, raw quotes or
reconstructed signals. The day selector reads stored results after close
without asking the broker for market data.

Each class has its own 40-row pages. No automatic deletion occurs. Capacity
is limited to 150,000 rows per account and 600,000 overall in addition to
filesystem and database limits. If storage admission fails, the current board
shows a history warning and earlier saved signals are preserved. A scanner
pause, logout or restart leaves the saved history intact.
