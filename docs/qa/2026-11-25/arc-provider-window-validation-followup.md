# Arc provider request/response validation — CV-51

2026-11-25. Audit-only. Candidate #830 immutable head 5ffff987fc56800630b7bdcfaf061f6c912d8709, backend/app/api/v1/endpoints/backtest.py blob 27e51a5082e845ff3fb13343627576d5ec149d6e. [Source L160–303](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py#L160-L303). Extends CV-27 and CV-35, not a new independent defect family.

## Executed evidence

Actual command python /mnt/data/arc-provider-window-audit/probe.py. Full extracted _candle_symbol and _load_backtest_candles source matched remote LF-joined length 6971/FNV-1a 93bd20d2 before execution. Executed original functions, with controlled datetime clock (2026-11-25 15:30), stub HTTPException, exact requested NIFTY 50 token mapping, request/body namespaces and async mock Kite historical provider; no API application import, TrueData path, network, actual broker or historical data. Asserted requested token 256265, 5minute interval, actual requested bounds 2026-11-13 15:30:00 to 2026-11-25 15:30:00 (7-day lookback plus 5-day retrieval buffer). Each mock returns independent fixture. Harness SHA256 dfbcf5c8bc06d80b2955f2799d53b9ae7c5ab7ddafe0b6b81b41a37e6d8d21f5; stdout SHA256 31773db5ebf29582a0bcb07f27f3f5f52d05883b14c2576255034e69faab13c5.

| Fixture | Expected under proposed request-aware strict contract | Observed | Result |
|---|---|---|---|
| 20 ordered 5m candles Nov 24 09:15–10:50 | Accept | ZERODHA_KITE | PASS |
| 20 candles Aug 24 09:15–10:50 | Reject stale out-of-range response | ZERODHA_KITE | FAIL |
| 20 candles Nov 26 09:15–10:50 | Reject future | ZERODHA_KITE | FAIL |
| 20 candles Nov 24 18:00–19:35 | Reject under ordinary-session contract | ZERODHA_KITE | FAIL |
| 20 candles Nov 24 09:15–09:34 at 1m intervals | Reject incompatible timeframe | ZERODHA_KITE | FAIL |
| 20 candles Nov 13 14:55–16:30 | Reject partially outside request window and ordinary session | ZERODHA_KITE | FAIL |
| 19 candles | Reject | 503 HISTORICAL_DATA_UNAVAILABLE | PASS |
| Duplicate timestamp | Reject | 503 INVALID_HISTORICAL_CANDLE | PASS |
| Malformed row | Reject | 503 INVALID_HISTORICAL_CANDLE | PASS |

9 comparisons, 4 pass/5 fail. Last out-of-window fixture also extends beyond ordinary-session hours; not an independent demonstration of session vs window cause. A short in-window series is accepted by the proposed minimal test, not proof of adequate full requested coverage. Exact session rules, label semantics, warmup allowance and partial/special-session policy need explicit versioned contract. No claim that actual provider produced these responses or that any market P&L was affected.

## CV-51 — request/response temporal provenance (proposed P0 research integrity; ARC-RCA-001/019/020/005)

The original loader constructs a provider date range and interval but validates only minimum count, OHLCV domains and timestamp monotonicity. It returns provider label without reconciling returned time bounds, interval identity, exchange calendar or completed-candle eligibility. Require requested and resolved time bounds, exact as-of observation/closure, supported timeframe semantics, session calendar and typed coverage errors. Separate indicator warmup from measured trade evaluation. Off-session or irregular sparse data may be legitimate only under explicit applicable instrument/calendar/provider contract. Keep fail-closed protections already observed for malformed, duplicate and short data. No verified canonical closure.

## Existing API test fixture diagnostic (supports CV-49/50 and CV-51)

[API tests #830](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/tests/api/test_unified_backtest_api.py), blob 28dafddc1d030bd6a4b564069eac0af51c4eeaec, L43–59 fixture source matched length 629/FNV-1a a1d3b056. Actual fixture_diagnostic.py ran original generator. It creates 120 5m rows on 2026-11-19 09:15 to 19:10. Under proposed ordinary 09:15–15:30 open-labelled session contract, 75 in session, 45 outside. Not a claim regarding special exchange sessions. Three successful-response tests assert provider/result shape, not executed funded trades. Against #831 futures default and 0.5 slippage, conservative lower bound of minimum open minus slippage times quantity (ignoring nonnegative fees):
- Kite unified, capital 100000, qty 65: 1592467.50.
- TrueData unified, capital 150000, qty 60: 1469970.00.
- Adaptive Edge compare, capital 150000, qty 130: 3184935.00.

These diagnostics are not additional counted test comparisons. API contract tests can legitimately pass without execution; do not infer they verify trade chronology, fees or economics. For integration, keep response shape tests separate and add realistic completed-session data, window/interval negative cases and funded deterministic execution checks. No original full pytest or API endpoint test executed. Diagnostic harness SHA256 fd728eed9db54039d6c06981ce9e120418b62a4bc6f77e6b357fdb9d0fc706e0; stdout a0aa59f62ccf9a40c7913fb4afc45b68cb088d09fab9132152db49cd1fc1c455.

## Reconciliation

Prior 279 reported distinct comparisons (164 pass/115 fail or mismatch) not rerun; 9 new (4 pass/5 fail) -> 288 cumulative reported (168 pass/120 fail or mismatch). 51 supplemental CV subcases mapped to 61 unchanged canonical investigation records. Full exact checkout, integrated tests, actual provider coverage, runtime, broker, independent economic validation and Arc To-do persistence remain unverified. Prior DNS/CI/cloud wallet blockers not retested here. No code fixes, production changes, risk changes, broker actions, merges or deployments.
