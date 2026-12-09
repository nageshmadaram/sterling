# ORT reference reconstruction

Signal-only implementation. No broker order creation or SAFE MODE/HALT changes.
Primary references: Noa Telegram #1976, #2636, #7237, #10036, #11677, #12023 and
the supplied Options Range Theory final / NOA Trading Insight PDFs.

Indian ORT: 09:15 opening reference; morning 30M CRT before 11:00; 09:30-11:00,
11:00-12:30, 12:30-14:00, 14:00-15:30 quarters. Use closed five-minute candles.
Observe actual option contracts separately. Model #1 requires synchronized
body-close confirmation after a purge and SMT. Do not add APEX/PCR/indicator
filters. Use range targets, not arbitrary reward multiples.

The exact body geometry, minimum threshold boundaries, expiry choice,
HTF narrative, OTE/KOD, prior-day handling, all-TS alternate confirmation,
and GIFT Nifty data remain unresolved. Candidate cards must explicitly state
that the reconstruction is not author-verified. Never label an annotated
author example as an independently reproduced trade. Historical replay
requires contemporaneous, synchronized OHLC and exact contract metadata.
