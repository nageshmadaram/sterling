# Arc — expanded canonical issue dossiers (section 15)

Audit only, 25 November 2026. Canonical master [index](arc-master-strategy-issue-register.md) is authoritative. Main b535eca9bbcfc840f6f421404b0b447d9b925552; candidates #830 5ffff987fc56800630b7bdcfaf061f6c912d8709, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e unmerged. This is an expanded field view of the same 61 records, not a second defect count. All 78 original aliases read back at their exact linked lines; 76 required by the attachment plus SG-17/18. Source text and historical reports are distinguished from current candidate observations, actual local tests, and unresolved user incidents. No item marked FIXED/VERIFIED. [Candidate verification](arc-implementation-candidate-verification.md), [authority crosswalk](arc-execution-authority-risk-crosswalk.md), [backlog](arc-prioritized-investigation-backlog.md), [readiness](arc-strategy-readiness-acceptance-spec.md), [inventory](arc-repository-strategy-inventory.md).

Every dossier contains the 22 fields requested by the attachment. Where evidence is insufficient, UNKNOWN remains explicit. Potential symptom and risk are not an assertion that an actual trader experienced it. Historical alias excerpts are preserved to prevent rewriting old evidence as current fact. Affected-scope labels are investigation scope, not proof every lane exhibits the issue. Mode details are cross-referenced in A–Q assessments. Source path links reference the baseline; candidate links go to the pinned relevant heads. Resolution requires objective acceptance plus independent exact-checkout verification, and runtime/economic evidence where applicable.

## ARC-RCA-001 — Data provenance / shared loader

**Canonical issue ID:** ARC-RCA-001

**Original IDs:** [ARC-STRAT-001](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L21), [SR-01](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L16), [SR-06](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L21)

**Title:** Data provenance / shared loader

**Category:** Data

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Missing provider data could become synthetic market results. Exact authenticated user incident not established.

**Actual behavior:** Synthetic fallback in baseline; #830 removes fallback for inspected unified route. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Reject missing provider history without generating real-market P&L.

**Root cause:** Synthetic fallback in baseline; #830 removes fallback for inspected unified route

**Contributing factors:** Related evidence subcases CV-27. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/5ffff987fc56800630b7bdcfaf061f6c912d8709); [ARC-STRAT-001](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L21), [SR-01](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L16), [SR-06](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L21)

**Test evidence:** See exact source or local test status of CV-27 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** False data provenance, economic inference (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. False data provenance, economic inference.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Reject missing provider history without generating real-market P&L.

**Current state:** #830 source candidate: fewer than 20 bars refuses; exact coverage/closure/provenance still unverified. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Reject missing provider history without generating real-market P&L. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-001: P0 — CONFIRMED-SOURCE — `_load_backtest_candles` silently manufactures `REPLAY_SIM` OHLCV when live historical data is missing or fewer than 20 bars. Production-named endpoint still returns results. — Report could be interpreted as historical strategy performance. **Fail closed for real-data research** with explicit typed provider error; keep synthetic simulations only in a separate opt-in test facility.
- SR-01: **P0 data integrity** — **CONFIRMED IN SOURCE** — Unified backtest substitutes procedurally generated OHLCV when fewer than 20 market bars exist. Thus a requested Kite/TrueData backtest may still produce trade/P&L output without real data. — [backtest.py lines 169–270](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L169-L270), especially 239–270 (`REPLAY_SIM`, `np.random`). — **Fail closed**: return a clear unavailable-data error in real-data research mode; no P&L, rankings or promotion. If synthetic demonstration is desired, require distinct explicit mode, separate route and prominent output type. Assert broker-offline returns non-success and no simulated trades.
- SR-06: **P1 spread of impact** — **CONFIRMED IN SOURCE** — Adaptive Edge V1/V2 compare also calls the same `_load_backtest_candles`, so its comparative edge can be contaminated by simulated/unrelated input. — [backtest.py lines 373–388](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L373-L388). — Apply the fail-closed provider and identity contract to both unified run and comparative route, verify A/B use identical authentic bars and identical price/execution assumptions.

</details>

## ARC-RCA-002 — Instrument identity

**Canonical issue ID:** ARC-RCA-002

**Original IDs:** [ARC-STRAT-002](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L22), [SR-02](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L17)

**Title:** Instrument identity

**Category:** Data

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Requested symbol can be evaluated on another market. Exact authenticated user incident not established.

**Actual behavior:** Baseline fallback; candidate rejects unknown Kite token; TrueData alias and owner scope review CV-27. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Exact instrument token or typed failure; SBIN must never replay NIFTY.

**Root cause:** Baseline fallback; candidate rejects unknown Kite token; TrueData alias and owner scope review CV-27

**Contributing factors:** Related evidence subcases CV-20, CV-23, CV-27. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/5ffff987fc56800630b7bdcfaf061f6c912d8709); [ARC-STRAT-002](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L22), [SR-02](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L17)

**Test evidence:** See exact source or local test status of CV-20, CV-23, CV-27 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Wrong contract and economic identity (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Wrong contract and economic identity.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Exact instrument token or typed failure; SBIN must never replay NIFTY.

**Current state:** #830 partial; no verified current provider receipt. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Exact instrument token or typed failure; SBIN must never replay NIFTY. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-002: P0 — CONFIRMED-SOURCE — For Kite symbols missing from `_KITE_HISTORY_TOKENS`, code fetches **NIFTY 50** candles rather than the requested instrument, then rewrites the output symbol back to the request. — Wrong-instrument returns and lot sizing cannot validate the selected stock/contract. Reject unavailable instruments; require exact identity and historical token matching.
- SR-02: **P0 data integrity** — **CONFIRMED IN SOURCE** — Unsupported Kite symbols silently use NIFTY 50 history/token, while the response is relabelled with the originally requested symbol. Even when a model note discloses the substitution, the result is not an instrument-specific backtest. — [backtest.py lines 145–166, 220, 295–313](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L145-L166); [existing test lines 160–172](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/api/test_unified_backtest_api.py#L160-L172) explicitly accepts SBIN→NIFTY. — Resolve exact instrument token from a dated instrument master or reject unsupported symbol; never present a different instrument's result as the user's requested symbol. Regression: SBIN must never replay NIFTY 50.

</details>

## ARC-RCA-003 — Portfolio semantics

**Canonical issue ID:** ARC-RCA-003

**Original IDs:** [ARC-STRAT-003](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L23)

**Title:** Portfolio semantics

**Category:** Portfolio

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Multi-instrument request can look like portfolio result. Exact authenticated user incident not established.

**Actual behavior:** Baseline single-series evaluation; #830 explicitly refuses unsupported multi scope. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Per-instrument ledger and aggregate exposure; otherwise unsupported.

**Root cause:** Baseline single-series evaluation; #830 explicitly refuses unsupported multi scope

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/5ffff987fc56800630b7bdcfaf061f6c912d8709); [ARC-STRAT-003](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L23)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Invalid portfolio conclusions (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Invalid portfolio conclusions.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Per-instrument ledger and aggregate exposure; otherwise unsupported.

**Current state:** #830 capability refusal, not portfolio implementation. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Per-instrument ledger and aggregate exposure; otherwise unsupported. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-003: P0 — CONFIRMED-SOURCE — Arc backtest scope UI sends `INDICES (...)`, `FNO_PORTFOLIO (...)`, or `ALL_FNO_STOCKS (...)` as **one symbolic label**; unified backend runs **one** candle series with no per-instrument portfolio aggregation. — A multi-instrument selection is not demonstrated to run a multi-instrument research campaign; disable those scopes until a real portfolio engine is implemented/tested.

</details>

## ARC-RCA-004 — Provenance display

**Canonical issue ID:** ARC-RCA-004

**Original IDs:** [ARC-STRAT-004](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L24)

**Title:** Provenance display

**Category:** Data/UI

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [frontend/src/components/backtest/UnifiedBacktestPane.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx)

**User symptom:** Potential: Real data badge can imply evidence before retrieval. Exact authenticated user incident not established.

**Actual behavior:** Candidate removes premature REAL DATA state; exact returned identity still unverified. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** No REAL DATA claim before provider verification.

**Root cause:** Candidate removes premature REAL DATA state; exact returned identity still unverified

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [frontend/src/components/backtest/UnifiedBacktestPane.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/5ffff987fc56800630b7bdcfaf061f6c912d8709); [ARC-STRAT-004](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L24)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misleading backtest confidence (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Misleading backtest confidence.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** No REAL DATA claim before provider verification.

**Current state:** #830 source change; UI regression unavailable. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: No REAL DATA claim before provider verification. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-004: P0 — CONFIRMED-SOURCE — Backtest UI announces `REAL DATA: ... ENGINE` **before data has been retrieved**, and colors the fallback status green even for `REPLAY_SIM`. — Misleading trust signal. Show `NOT VERIFIED` until success and source provenance, clearly mark synthetic and prevent misleading performance certification.

</details>

## ARC-RCA-005 — API test contract

**Canonical issue ID:** ARC-RCA-005

**Original IDs:** [ARC-STRAT-005](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L25), [SR-05](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L20)

**Title:** API test contract

**Category:** Tests

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/tests/api/test_unified_backtest_api.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/api/test_unified_backtest_api.py)

**User symptom:** Potential: False confidence from tests accepting synthetic fallback. Exact authenticated user incident not established.

**Actual behavior:** Candidate adds negative cases; no exact-checkout test result. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Offline/wrong symbol negative tests; no fabricated result.

**Root cause:** Candidate adds negative cases; no exact-checkout test result

**Contributing factors:** Related evidence subcases CV-06. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/tests/api/test_unified_backtest_api.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/api/test_unified_backtest_api.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/5ffff987fc56800630b7bdcfaf061f6c912d8709); [ARC-STRAT-005](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L25), [SR-05](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L20)

**Test evidence:** See exact source or local test status of CV-06 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Defect escapes and false certification (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Defect escapes and false certification.

**Dependencies:** W0: W0 evidence scope.

**Acceptance criteria:** Offline/wrong symbol negative tests; no fabricated result.

**Current state:** #830 tests written, not verified executed. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Offline/wrong symbol negative tests; no fabricated result. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-005: P0 — CONFIRMED-SOURCE — API tests assert successful responses for data-provider requests without requiring provider-backed bars; a test explicitly accepts replay of `SBIN` as NIFTY 50, and `sample_real_candles` is actually generated with NumPy. — Tests certify API shape but not market-data fidelity. Replace misleading acceptance tests with negative tests for missing history/provider and exact instrument validation; retain properly labeled synthetic unit fixtures.
- SR-05: **P0 test design** — **CONFIRMED IN SOURCE** — API tests expect HTTP 200 for broker-source runs without stubbing actual market data and explicitly require stock→NIFTY substitution. Tests thereby treat the dangerous behavior as accepted functionality, rather than requiring truthful provenance. — [test_unified_backtest_api.py tests at lines 43, 68, 93, 160](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/api/test_unified_backtest_api.py#L43-L172). — Rewrite with controlled real-candle fixtures, deliberate provider-outage cases, unknown symbol and wrong-symbol rejection, plus assertion that no trade summary is emitted when provenance fails.

</details>

## ARC-RCA-006 — Research catalog

**Canonical issue ID:** ARC-RCA-006

**Original IDs:** [ARC-STRAT-006](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L26), [SR-08](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L23)

**Title:** Research catalog

**Category:** Catalog

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Some advertised models absent from picker or described inaccurately. Exact authenticated user incident not established.

**Actual behavior:** API catalog advertises native-like labels; unified engine uses surrogates; #830 scope restriction does not fix catalog math. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Truthful mode-specific capabilities and unsupported reasons.

**Root cause:** API catalog advertises native-like labels; unified engine uses surrogates; #830 scope restriction does not fix catalog math

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [ARC-STRAT-006](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L26), [SR-08](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L23)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misinterpreted capability (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Misinterpreted capability.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Truthful mode-specific capabilities and unsupported reasons.

**Current state:** Unresolved source discrepancy; verify capability mapping. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Truthful mode-specific capabilities and unsupported reasons. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-006: P1 — CONFIRMED-SOURCE — Unified API advertises six backtest strategy IDs but `UnifiedBacktestPane` filters picker to `supertrend` and `ema_trend`. — Inconsistent discovery/availability. Explicitly categorize release-ready, research-only and unsupported strategies; provide capability-based picker and reasons.
- SR-08: **P1 feature gap** — **CONFIRMED FOR THE UNIFIED BACKTEST SCREEN** — Backend advertises six backtest strategies but unified frontend picker allows only `supertrend` and `ema_trend`. This does not by itself establish that creating arbitrary strategies is impossible anywhere in Sterling. — [UnifiedBacktestPane.tsx line 45, 74–78](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx#L45-L78); [backtest.py lines 16–80](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L16-L80). — Clarify supported vs research-only catalog, show disabled reasons and establish one contract for available study strategies; do not automatically authorize live trades.

</details>

## ARC-RCA-007 — Signal definitions and parity

**Canonical issue ID:** ARC-RCA-007

**Original IDs:** [ARC-STRAT-007](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L27), [ARC-STRAT-020](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L27), [ARC-STRAT-028](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L35)

**Title:** Signal definitions and parity

**Category:** Signals

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); native sterling-kite / supertrend and snapback

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Signals differ between native engine and research. Exact authenticated user incident not established.

**Actual behavior:** Two ST+EMA50 vs triple ST/HA; Adaptive Edge/Navigator/RSI labels differ; CV-02/03/26. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Versioned math, golden vectors and explicit surrogate models; separately test indicator averaging.

**Root cause:** Two ST+EMA50 vs triple ST/HA; Adaptive Edge/Navigator/RSI labels differ; CV-02/03/26

**Contributing factors:** Related evidence subcases CV-02, CV-03, CV-26. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/861c05c1fcdf63112bfc9facca635c5bb11a5e6e); [ARC-STRAT-007](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L27), [ARC-STRAT-020](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L27), [ARC-STRAT-028](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L35)

**Test evidence:** CV-26 actual 6 fragment probes (4 pass/2 fail); other related mechanisms not implied tested.

**User impact:** Invalid signal parity and look-ahead (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Invalid signal parity and look-ahead.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Versioned math, golden vectors and explicit surrogate models; separately test indicator averaging.

**Current state:** Source mismatch remains; #833 dedicated candidate closer but not verified; CV-26 executed. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Versioned math, golden vectors and explicit surrogate models; separately test indicator averaging. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-007: P1 — CONFIRMED-SOURCE — API strategy descriptions do not consistently match actual signal formulas: `supertrend` described as triple/Hull/multi-timeframe but signal code uses two SuperTrends plus EMA50; `adaptive_edge` is described as POC/order-flow but backtest uses rolling high/low, VWAP and ATR; `navigator` describes gamma walls but backtest uses Bollinger/Keltner. — A user may test a different hypothesis from the strategy that was advertised. Align descriptions with code and provide immutable strategy-version/parameter manifests; verify separately whether live engine intentionally differs.
- ARC-STRAT-020: P1 — CONFIRMED-SOURCE — The engine's strategy descriptions/pickers are not equivalent to live: unified `supertrend` uses two SuperTrend lines and EMA50, while documented live SuperTrend uses three STs and HA; `adaptive_edge` unified is price/VWAP breakout, while runtime executes `run_strategy_semantics_pipeline`. — Distinct IDs and strategy-version manifests; map UI to the **identical production signal function** for comparable replay or label the unified replay exploratory. Add golden-vector signal-parity checks.
- ARC-STRAT-028: P1 — CONFIRMED-SOURCE — SuperTrend ATR uses a simple rolling mean (rather than standard Wilder/RMA), RSI also uses SMA of gains/losses; labels such as “Triple SuperTrend”, “RSI divergence”, “institutional volume profile/gamma walls” exceed the actual unified computations. — Rename these indicators and strategies to implemented definitions, or implement the documented definitions, then freeze test vectors.

</details>

## ARC-RCA-008 — Determinism

**Canonical issue ID:** ARC-RCA-008

**Original IDs:** [ARC-STRAT-008](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L28), [SR-04](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L19)

**Title:** Determinism

**Category:** Determinism

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Same request may generate differing synthetic results. Exact authenticated user incident not established.

**Actual behavior:** Baseline process-dependent hash seed; #830 removes synthetic fallback on route. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Stable local seed, synthetic demo segregation.

**Root cause:** Baseline process-dependent hash seed; #830 removes synthetic fallback on route

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [ARC-STRAT-008](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L28), [SR-04](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L19)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Irreproducible research (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Irreproducible research.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Stable local seed, synthetic demo segregation.

**Current state:** Candidate source removes specific fallback; other synthetic paths need independent provenance. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Stable local seed, synthetic demo segregation. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-008: P1 — CONFIRMED-SOURCE — Python `hash(sym + timeframe + provider)` supplies the synthetic RNG seed. Python process hash randomization makes this nonportable across processes. — Same request may yield different simulated series after restart; use stable seed for test-only simulations and never compare those returns with historical performance.
- SR-04: **P1 reproducibility** — **CONFIRMED IN SOURCE** — Synthetic path seeds numpy with Python's process-randomized `hash(...)` and synthesizes timestamp bars on a continuous frequency, not a verified exchange session. Outputs need not reproduce across processes and are not exchange-session histories. — [backtest.py lines 240–268](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L240-L268). — Remove synthetic path from performance research; if retained for demos, use stable hash + local RNG, explicit simulated calendar/seed/version and a distinct response type.

</details>

## ARC-RCA-009 — Provider diagnostics

**Canonical issue ID:** ARC-RCA-009

**Original IDs:** [ARC-STRAT-009](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L29), [SR-03](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L18)

**Title:** Provider diagnostics

**Category:** Diagnostics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Provider failures can be hidden behind generic result. Exact authenticated user incident not established.

**Actual behavior:** Candidate logs exception type and refuses missing bars; reason remains generic. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Typed, redacted provider errors; no silent fallback.

**Root cause:** Candidate logs exception type and refuses missing bars; reason remains generic

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/5ffff987fc56800630b7bdcfaf061f6c912d8709); [ARC-STRAT-009](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L29), [SR-03](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L18)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Failure diagnosis and evidence gaps (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Failure diagnosis and evidence gaps.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Typed, redacted provider errors; no silent fallback.

**Current state:** #830 partial; typed coverage/auth/identity errors pending. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Typed, redacted provider errors; no silent fallback. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-009: P1 — CONFIRMED-SOURCE — Kite and TrueData historical fetch exception handlers use `except Exception: pass`, eliminating causal error details before simulated fallback. — Provider/permission/rate-limit/history errors are obscured. Return typed, traceable error and safe operator diagnostics; never expose secrets.
- SR-03: **P1 observability** — **CONFIRMED IN SOURCE** — Provider retrieval exceptions are swallowed, losing diagnostics for authentication, invalid token, network, quota or data-coverage failures before simulated fallback. — [backtest.py lines 183–241](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py#L183-L241). — Return structured provider/source/coverage failure categories; log sanitized exceptions without credentials; surface missing bars, requested symbol, interval, market calendar and date range.

</details>

## ARC-RCA-010 — Scope and eligibility

**Canonical issue ID:** ARC-RCA-010

**Original IDs:** [ARC-STRAT-010](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L30), [SR-09](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L24), [SG-14](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L169), [SG-17](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L191)

**Title:** Scope and eligibility

**Category:** Scope

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified; archived, simulation and advisory families

**Affected components:** [backend/app/core/release_scope.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py)

**User symptom:** Potential: Research, archive and live capability confused. Exact authenticated user incident not established.

**Actual behavior:** Four potential live originators; EMA verified sim; archived sim opt-in; Navigator advisory. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Match current release policy to UI; verify simulated and advisory restrictions.

**Root cause:** Four potential live originators; EMA verified sim; archived sim opt-in; Navigator advisory

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED / historical UI at master baseline; current source status separately below.

**Code references:** [backend/app/core/release_scope.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py); [ARC-STRAT-010](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L30), [SR-09](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L24), [SG-14](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L169), [SG-17](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L191)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unauthorized expectations or misclassified readiness (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Unauthorized expectations or misclassified readiness.

**Dependencies:** W0: W0 evidence scope.

**Acceptance criteria:** Match current release policy to UI; verify simulated and advisory restrictions.

**Current state:** Inventory expanded; actual deployed flags/roles unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Match current release policy to UI; verify simulated and advisory restrictions. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-010: P1 — CONFIRMED-SOURCE — Production `release_scope.py` allows four live-originator IDs, while the unified research API offers different IDs; `ema_trend` is only simulated; advisory/research flows are separate. — Strategy discovery, backtesting and live eligibility are different contracts. Add explicit capability mapping so UI never implies a research strategy is live-executable. Do not relax SAFE_MODE or originator policy.
- SR-09: **P1 documentation/contract** — **CONFIRMED DOCUMENTATION AMBIGUITY** — `STRATEGIES.md` says opt-in can permit archived entries, but canonical `release_scope.py` permits Adaptive Edge/Intraday/Opening Volume only for simulated user identities, not normal live origination. This is an important user expectation mismatch, not evidence of a broken risk gate. — [STRATEGIES.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/STRATEGIES.md) and [release_scope.py lines 25–43](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py#L25-L43). — State separate research/simulation/live permissions consistently in UI, docs and tests; retain restrictive live scope unless explicitly authorized, proven and safety-reviewed.
- SG-14: P2 — User — Live-readiness button and "certification checks" shown on a paper-only engine (`EmaTrendSettings.tsx:89-110`); live scaffolding (`services/ema_trend/live_*.py`) exists but cannot originate (`release_scope.py:29-33`) — Verified (read)
- SG-17: 

</details>

## ARC-RCA-011 — Authoring

**Canonical issue ID:** ARC-RCA-011

**Original IDs:** [ARC-STRAT-011](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L31), [ARC-STRAT-033](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L40), [SR-10](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L25)

**Title:** Authoring

**Category:** Authoring

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified

**Affected components:** [frontend/src/components/kite/config/useConfigPatch.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/config/useConfigPatch.ts); [backend/app/api/v1/endpoints/kite_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/kite_engine.py)

**User symptom:** Reported: User reports cannot reliably create/edit/save/activate strategies. Exact authenticated user incident not established.

**Actual behavior:** Built-in config and plan authoring surfaces exist; arbitrary rule-builder lifecycle not established; exact failure unknown. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Reproduce create/edit/save/activate; owner, revision, CAS and readback.

**Root cause:** User incident root cause UNKNOWN; independent related mechanisms must not be substituted for incident lineage.

**Contributing factors:** Related evidence subcases CV-16. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** REPORTED at master baseline; current source status separately below.

**Code references:** [frontend/src/components/kite/config/useConfigPatch.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/config/useConfigPatch.ts); [backend/app/api/v1/endpoints/kite_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/kite_engine.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/861c05c1fcdf63112bfc9facca635c5bb11a5e6e); [ARC-STRAT-011](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L31), [ARC-STRAT-033](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L40), [SR-10](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L25)

**Test evidence:** See exact source or local test status of CV-16 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Cannot trust config changes or revisions (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Cannot trust config changes or revisions.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Reproduce create/edit/save/activate; owner, revision, CAS and readback.

**Current state:** Reported, not reproduced; candidate #833 Price Rules edit source only. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Reproduce create/edit/save/activate; owner, revision, CAS and readback. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-011: P1 — REPORTED / UNKNOWN RCA — Creating a strategy, saving it, modifying an existing strategy and publishing updates reportedly do not work. — Trace actual Arc page -> UI mutation -> API -> auth/workspace -> schema -> persistence -> version activation; reproduce each failing request with redacted trace and immutable test fixture. No root cause established yet.
- ARC-STRAT-033: P1 — REPORTED, UNKNOWN RCA — Strategy create/edit/update/activate failures, mismatched live entry/exit and broker P&L were reported by the user, **not reproduced** by this GitHub source audit. — Capture redacted API response, config revision, ownership/permissions, persisted strategy ID, rejection reason, event journal, broker acknowledgement, GTT and exit/fill reconciliation.
- SR-10: **P1 requested functionality** — **USER-REPORTED; ROOT CAUSE UNVERIFIED** — Creating a new strategy or saving edits to an existing strategy reportedly does not work. Repository code search did not establish a complete, verified create/edit→persistence→readback flow; **absence from search is not proof of absence**. — User's 2026-11-25 report; no confirmed reproducible trace or error yet. — Trace UI action → API request/validation → persistence/version ID → reload/readback → research-run selection. Build contract tests for create, update, rollback and concurrent versions; record precise failing step.

</details>

## ARC-RCA-012 — Execution and user losses

**Canonical issue ID:** ARC-RCA-012

**Original IDs:** [ARC-STRAT-012](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L32), [ARC-STRAT-033](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L40), [SR-11](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L26), [SR-12](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L27)

**Title:** Execution and user losses

**Category:** Execution

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified

**Affected components:** [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [backend/app/services/kite_engine/execution_lifecycle.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/execution_lifecycle.py)

**User symptom:** Reported: User reports unexpected entry/exit and losses. Exact authenticated user incident not established.

**Actual behavior:** Original incident root unknown; CV-09/12–20/23–25 conditional boundaries reproduced or reviewed. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Join signal, refusal, intent, fill, stop, exit, costs and broker ledger; unknown cause.

**Root cause:** User incident root cause UNKNOWN; independent related mechanisms must not be substituted for incident lineage.

**Contributing factors:** Related evidence subcases CV-09, CV-12, CV-13, CV-14, CV-15, CV-17, CV-18, CV-19, CV-20, CV-22, CV-23, CV-24, CV-25. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** REPORTED at master baseline; current source status separately below.

**Code references:** [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [backend/app/services/kite_engine/execution_lifecycle.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/execution_lifecycle.py); [ARC-STRAT-012](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L32), [ARC-STRAT-033](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L40), [SR-11](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L26), [SR-12](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L27)

**Test evidence:** See exact source or local test status of CV-09, CV-12, CV-13, CV-14, CV-15, CV-17, CV-18, CV-19, CV-20, CV-22, CV-23, CV-24, CV-25 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Residual exposure, duplicate orders, wrong ownership or P&L (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Residual exposure, duplicate orders, wrong ownership or P&L.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Join signal, refusal, intent, fill, stop, exit, costs and broker ledger; unknown cause.

**Current state:** Open; canonical incident joins and actual broker reachability unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Join signal, refusal, intent, fill, stop, exit, costs and broker ledger; unknown cause. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-012: P0 — REPORTED / UNKNOWN RCA — Entries, exits and stop/target behavior reportedly do not work; actual profit/loss and backtesting reportedly show losses. — Distinguish genuine negative expectancy from discrepancies in market data, signal timing, order state, broker fills, protective exits and P&L attribution. Require event-by-event journal and broker reconciliation; no profitability guarantee or inferred cause.
- ARC-STRAT-033: P1 — REPORTED, UNKNOWN RCA — Strategy create/edit/update/activate failures, mismatched live entry/exit and broker P&L were reported by the user, **not reproduced** by this GitHub source audit. — Capture redacted API response, config revision, ownership/permissions, persisted strategy ID, rejection reason, event journal, broker acknowledgement, GTT and exit/fill reconciliation.
- SR-11: **P0 user-impact if confirmed** — **USER-REPORTED; ROOT CAUSE UNVERIFIED** — Signals, entry timing, exit timing or fills reportedly behave incorrectly. No broker-order audit, signal event log or reproducible live/paper trace has been verified here. — User's report; candidate paths include `backend/app/services/kite_engine/`, `backend/app/engines/sterling_kite_engine/`, `backend/app/engines/adaptive_edge/` and execution journals. — Reconstruct one deterministic signal→risk decision→order intent→broker ack/fill→stop/exit ledger, reconcile timestamp, candle closure, idempotency, fees and order states. Preserve kill switch and current controls.
- SR-12: **P0 economic claim** — **USER-REPORTED LOSSES; ECONOMIC CAUSE UNKNOWN** — User reports strategy losses in backtests. Causes could be real lack of edge, trading frictions, selected sample/regime, inappropriate options assumptions or implementation defects. We cannot assign the cause without authentic trade-by-trade dataset and an apples-to-apples baseline. — User report; [STRATEGIES.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/STRATEGIES.md) explicitly cautions that certain long-option SuperTrend studies were not OOS net-positive. — Only after SR-01–06: versioned reproducible trade ledger, realistic friction, execution parity, walk-forward and held-out samples, stability by market/regime; promote only if net-positive robustly and independently validated.

</details>

## ARC-RCA-013 — Modelled options

**Canonical issue ID:** ARC-RCA-013

**Original IDs:** [ARC-STRAT-013](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L33), [ARC-STRAT-026](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L33), [SR-07](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L22)

**Title:** Modelled options

**Category:** Model

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); dedicated sterling-kite / supertrend modeled replay

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py)

**User symptom:** Potential: Theoretical premium interpreted as executed option history. Exact authenticated user incident not established.

**Actual behavior:** Modeled price/decay assumptions; #831 adjusts calendar theta/delta semantics, no authentic option fills. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Separate theoretical premium results; exact contract/bid-ask/fees for authoritative fills.

**Root cause:** Modeled price/decay assumptions; #831 adjusts calendar theta/delta semantics, no authentic option fills

**Contributing factors:** Related evidence subcases CV-08. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED / design limitation at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py); [ARC-STRAT-013](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L33), [ARC-STRAT-026](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L33), [SR-07](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/strategy-reliability-root-cause-register.md#L22)

**Test evidence:** See exact source or local test status of CV-08 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Biased premiums, costs and profitability (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Biased premiums, costs and profitability.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Separate theoretical premium results; exact contract/bid-ask/fees for authoritative fills.

**Current state:** Model limitation persists; candidate accounting source changes not actual fills. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Separate theoretical premium results; exact contract/bid-ask/fees for authoritative fills. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-013: P1 — HYPOTHESIS requiring research — Options returns may rely on modelled premium/delta/theta rather than actual dated option-chain candles (UI explicitly labels `modelled_premium`). — Validate exact strike/expiry, historical option OHLC, contract multiplier and trading charges. Modelled premium studies must be conspicuously segregated from broker-realistic option backtests.
- ARC-STRAT-026: P1 — CONFIRMED-SOURCE — Unified backtester models option economics as fixed moneyness delta and ATR theta against estimated premium (~1% spot), with no real strike/expiry option prices, stochastic IV, gamma, liquidity or actual fill checks. — Treat as a separate theoretical sensitivity simulator; for approval require exact option token, strike, expiry, premium candles, spread, bid/ask, fees, fills and expiry management.
- SR-07: **P1 strategy research limitation** — **CONFIRMED LIMITATION, NOT AUTOMATICALLY A BUG** — Options P&L can be **modelled premium**, not actual historical executable option fills. A separate Kite backtest explicitly uses Black–Scholes-priced synthetic premiums; real listed options are restricted to available expiry-cycle history. — [UnifiedBacktestPane.tsx lines 47–65](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx#L47-L65); [kite_engine/backtest_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest_service.py). — Keep modelled results labelled research-only; validate options strategies using dated bid/ask, expiry, strike, IV, spread, fees, realistic slippage and fill feasibility before claims of profitable live edge.

</details>

## ARC-RCA-014 — Duplicate run UI

**Canonical issue ID:** ARC-RCA-014

**Original IDs:** [ARC-STRAT-014](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L34)

**Title:** Duplicate run UI

**Category:** UI

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [frontend/src/components/backtest/UnifiedBacktestPane.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx)

**User symptom:** Potential: Multiple apparent run actions/conflicting requests. Exact authenticated user incident not established.

**Actual behavior:** Original source finding; candidate current click concurrency not revalidated. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** One obvious action and in-flight dedup.

**Root cause:** Original source finding; candidate current click concurrency not revalidated

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [frontend/src/components/backtest/UnifiedBacktestPane.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/backtest/UnifiedBacktestPane.tsx); [ARC-STRAT-014](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-backtest-root-cause-ledger.md#L34)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Duplicate or confusing runs (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Duplicate or confusing runs.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** One obvious action and in-flight dedup.

**Current state:** Open current UI verification. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: One obvious action and in-flight dedup. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-014: P2 — CONFIRMED-SOURCE — Two adjacent `Run Backtest` buttons invoke the same mutation in `UnifiedBacktestPane`. — Duplicated UI path can confuse operation. Remove one with a focused frontend regression; this is not the cause of strategy losses.

</details>

## ARC-RCA-015 — Same-bar ordering

**Canonical issue ID:** ARC-RCA-015

**Original IDs:** [ARC-STRAT-015](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L22)

**Title:** Same-bar ordering

**Category:** Chronology

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); sterling-kite / supertrend replay

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py)

**User symptom:** Potential: Same candle can hit stop and target with unknown order. Exact authenticated user incident not established.

**Actual behavior:** #831 adverse-first gap-aware handling; CV-01/07 expiry/deadline chronology remains. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Adverse-first or uncertainty/tick evidence; test both trajectories.

**Root cause:** #831 adverse-first gap-aware handling; CV-01/07 expiry/deadline chronology remains

**Contributing factors:** Related evidence subcases CV-01, CV-07. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py); [ARC-STRAT-015](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L22)

**Test evidence:** See exact source or local test status of CV-01, CV-07 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Optimistic exit fills and look-ahead (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Optimistic exit fills and look-ahead.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Adverse-first or uncertainty/tick evidence; test both trajectories.

**Current state:** Partial source corrections; isolated defect tests remain. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Adverse-first or uncertainty/tick evidence; test both trajectories. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-015: P0 — CONFIRMED-SOURCE — In `unified_engine.py`, Adaptive Edge tranche A can be marked filled on current bar high/low **before** checking whether its hard stop was also hit. No recorded OHLC order can establish which occurred first. — If both stop and target are touched in a bar, use adverse-first fill, explicit uncertainty, or finer event/tick data. Never assert a favorable execution sequence from OHLC alone.

</details>

## ARC-RCA-016 — Trailing chronology

**Canonical issue ID:** ARC-RCA-016

**Original IDs:** [ARC-STRAT-016](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L23)

**Title:** Trailing chronology

**Category:** Chronology

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Trail moves using information not available at earlier fill. Exact authenticated user incident not established.

**Actual behavior:** #831 next-bar trail update and standing stop resolution. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Next eligible bar or ordered tick application.

**Root cause:** #831 next-bar trail update and standing stop resolution

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [ARC-STRAT-016](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L23)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Inflated performance or impossible stop execution (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Inflated performance or impossible stop execution.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Next eligible bar or ordered tick application.

**Current state:** Candidate source correction; actual regression unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Next eligible bar or ordered tick application. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-016: P0 — CONFIRMED-SOURCE — Dynamic trailing stop uses current candle's full-bar MFE and **close** to tighten the stop, then compares it against that **same bar's** low/high; newly determined stop cannot be assumed active earlier in that candle. — Apply newly determined trails on **next** eligible bar, or reconstruct and timestamp event-level trail updates from actual tick data. Test both high-first and low-first trajectories.

</details>

## ARC-RCA-017 — Tranche accounting

**Canonical issue ID:** ARC-RCA-017

**Original IDs:** [ARC-STRAT-017](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L24)

**Title:** Tranche accounting

**Category:** Accounting

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); adaptive_edge tranche model

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Partial-exit proceeds/fees can be lost or double counted. Exact authenticated user incident not established.

**Actual behavior:** #831 frozen tranche, per-order charges and residual accounting. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Independent quantities, fees, realized cash and MTM.

**Root cause:** #831 frozen tranche, per-order charges and residual accounting

**Contributing factors:** Related evidence subcases CV-14. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [ARC-STRAT-017](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L24)

**Test evidence:** See exact source or local test status of CV-14 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Incorrect realized and total P&L (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Incorrect realized and total P&L.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Independent quantities, fees, realized cash and MTM.

**Current state:** Candidate source correction, integrated and exact ledger proof pending. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Independent quantities, fees, realized cash and MTM. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-017: P0 — CONFIRMED-SOURCE — After tranche A is flagged closed, the backtest postpones accounting of its P&L until the final tranche-B exit; quantity is not reduced in the open-position state and separate tranche exit commissions are not applied. — Model two distinct fills, quantities, fees and realized P&L; mark partial holdings to market; recover correctly if tranche B remains open at test end.

</details>

## ARC-RCA-018 — Equity and terminal exposure

**Canonical issue ID:** ARC-RCA-018

**Original IDs:** [ARC-STRAT-018](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L25), [ARC-STRAT-019](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L26)

**Title:** Equity and terminal exposure

**Category:** Accounting

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); sterling-kite / supertrend replay

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py)

**User symptom:** Potential: Equity omits open loss or final marks appear completed. Exact authenticated user incident not established.

**Actual behavior:** #831 mark equity and terminal modeled liquidation; #833 CV-08 terminal classification. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Full MTM, starting equity and explicit open position at test end.

**Root cause:** #831 mark equity and terminal modeled liquidation; #833 CV-08 terminal classification

**Contributing factors:** Related evidence subcases CV-08. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py); [ARC-STRAT-018](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L25), [ARC-STRAT-019](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L26)

**Test evidence:** See exact source or local test status of CV-08 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Misstated DD, trade count, expectancy (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Misstated DD, trade count, expectancy.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Full MTM, starting equity and explicit open position at test end.

**Current state:** Partial; modeled completed vs unresolved marks separate. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Full MTM, starting equity and explicit open position at test end. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-018: P0 — CONFIRMED-SOURCE — Daily/candle equity curve and drawdown are computed from **realized cash after closed trades only**, ignoring open-position MTM, floating drawdown, margin and gap risk. — Record mark-to-market equity at every observation, plus realized cash separately; compute peak-to-trough on total account equity, and reconcile the terminal position.
- ARC-STRAT-019: P0 — CONFIRMED-SOURCE — A position still open at the end of the input candles is neither closed nor reported in the unified return. A prior tranche A partial exit can disappear from report as well. — Return explicit open-position state, last quote and MTM exposure; do not silently conclude the strategy made no loss when risk remains.

</details>

## ARC-RCA-019 — Fabricated volume

**Canonical issue ID:** ARC-RCA-019

**Original IDs:** [ARC-STRAT-021](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L28)

**Title:** Fabricated volume

**Category:** Data/causality

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py)

**User symptom:** Potential: Missing/zero volume changes or fabricates volume-dependent signals. Exact authenticated user incident not established.

**Actual behavior:** Candidate validates input but .any() whole tape changes earlier branch CV-26. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** No volume-dependent signals without authentic volume.

**Root cause:** Candidate validates input but .any() whole tape changes earlier branch CV-26

**Contributing factors:** Related evidence subcases CV-26, CV-27. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [ARC-STRAT-021](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L28)

**Test evidence:** CV-26 actual 6 fragment probes (4 pass/2 fail); other related mechanisms not implied tested.

**User impact:** Noncausal signal selection and proxy confusion (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Noncausal signal selection and proxy confusion.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** No volume-dependent signals without authentic volume.

**Current state:** CV-26 reproduced directional; Adaptive Edge common branch requires own check. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: No volume-dependent signals without authentic volume. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-021: P1 — CONFIRMED-SOURCE — Missing `volume` is replaced with constant `1000.0` in unified engine, which makes `has_vol` true. The intended no-volume branch is bypassed and volume-surge/VWAP logic operates on fabricated volume. — Fail closed for volume-dependent strategies or mark invalid/unavailable volume explicitly; test flat fabricated volume is never treated as true tape.

</details>

## ARC-RCA-020 — Inferred timestamps

**Canonical issue ID:** ARC-RCA-020

**Original IDs:** [ARC-STRAT-022](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L29)

**Title:** Inferred timestamps

**Category:** Time

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); sterling-kite / supertrend replay

**Affected components:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py)

**User symptom:** Potential: Inferred/open timestamps can be treated as completed observations. Exact authenticated user incident not established.

**Actual behavior:** #830 timestamps normalized IST; CV-01 post-expiry close at opening timestamp, CV-07 deadline. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Exact timezone, exchange sessions and chronology.

**Root cause:** #830 timestamps normalized IST; CV-01 post-expiry close at opening timestamp, CV-07 deadline

**Contributing factors:** Related evidence subcases CV-01, CV-07, CV-26, CV-27. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/backtest.py); [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/backtest.py); [ARC-STRAT-022](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L29)

**Test evidence:** CV-26 actual 6 fragment probes (4 pass/2 fail); other related mechanisms not implied tested.

**User impact:** Look-ahead, invalid session/expiry (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Look-ahead, invalid session/expiry.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Exact timezone, exchange sessions and chronology.

**Current state:** Partial; closure, exact calendar/coverage and execution-event evidence pending. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Exact timezone, exchange sessions and chronology. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-022: P1 — CONFIRMED-SOURCE — Missing candle timestamps are silently replaced by `pd.date_range(end=now())`; the engine assumes `dt.hour` represents IST for the 09:15 toxicity window and 15:15 session cutoff without requiring exchange-local normalized timestamps. — Demand authentic timezone-aware exchange timestamps, preserve source time zone, convert to Asia/Kolkata before strategy cutoffs, and reject unknown chronology.

</details>

## ARC-RCA-021 — CAGR

**Canonical issue ID:** ARC-RCA-021

**Original IDs:** [ARC-STRAT-023](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L30)

**Title:** CAGR

**Category:** Statistics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: CAGR based on approximate or wrong duration. Exact authenticated user incident not established.

**Actual behavior:** #831 elapsed-calendar annualization source changes. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** True elapsed calendar dates, no out-of-scope df.

**Root cause:** #831 elapsed-calendar annualization source changes

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [ARC-STRAT-023](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L30)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misleading annual return (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Misleading annual return.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** True elapsed calendar dates, no out-of-scope df.

**Current state:** Source correction; short/zero/nonpositive capital and dates test pending. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: True elapsed calendar dates, no out-of-scope df. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-023: P1 — CONFIRMED-SOURCE — `_compute_metrics()` references `df["dt"]` even though `df` is **not defined in that function**. The exception handler unconditionally substitutes `total_bars / 75` as calendar days, so reported CAGR does not use true elapsed dates. — Pass start/end timestamps directly, assert finite return and elapsed duration; test intraday versus multi-day cases.

</details>

## ARC-RCA-022 — Risk statistics

**Canonical issue ID:** ARC-RCA-022

**Original IDs:** [ARC-STRAT-024](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L31)

**Title:** Risk statistics

**Category:** Statistics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Annualized ratios and profit factor mislead. Exact authenticated user incident not established.

**Actual behavior:** #831 daily-session ratios but PF=99 sentinel remains for no losses; CV-08 in dedicated replay. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Correct sample frequency; undefined ratios not sentinels.

**Root cause:** #831 daily-session ratios but PF=99 sentinel remains for no losses; CV-08 in dedicated replay

**Contributing factors:** Related evidence subcases CV-08. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [ARC-STRAT-024](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L31)

**Test evidence:** See exact source or local test status of CV-08 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Distorted comparative risk statistics (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Distorted comparative risk statistics.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Correct sample frequency; undefined ratios not sentinels.

**Current state:** Partial; explicit undefined measures and denominator validation. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Correct sample frequency; undefined ratios not sentinels. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-024: P1 — CONFIRMED-SOURCE — Sharpe annualizes **per-trade** returns using `sqrt(252)` as if they were daily returns; Sortino substitutes `sharpe * 1.5` when downside dispersion is unavailable; profit factor is hardcoded to `99.0` when no losses were observed. — Derive time-weighted daily/equity-series returns and use explicit undefined/not-estimable values. No fake finite ratios.

</details>

## ARC-RCA-023 — MAE/MFE

**Canonical issue ID:** ARC-RCA-023

**Original IDs:** [ARC-STRAT-025](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L32)

**Title:** MAE/MFE

**Category:** Statistics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Excursions may include post-exit candle range. Exact authenticated user incident not established.

**Actual behavior:** Ordered intra-candle price path unavailable from OHLC. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Excursions limited to actual exposure.

**Root cause:** Ordered intra-candle price path unavailable from OHLC

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [ARC-STRAT-025](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L32)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Optimistic MAE/MFE and calibration (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Optimistic MAE/MFE and calibration.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Excursions limited to actual exposure.

**Current state:** Current detailed path unknown; require ordered tick evidence or conservative bounds. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Excursions limited to actual exposure. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-025: P1 — CONFIRMED-SOURCE — MAE and MFE use the **entire exit candle's** high/low even if simulated stop, target, or reversal occurred first; exposure after an exit is incorrectly counted in excursion statistics. — Compute excursions only while position open, using ordered ticks when possible; otherwise bound estimates with stated uncertainty.

</details>

## ARC-RCA-024 — Unequal comparison costs

**Canonical issue ID:** ARC-RCA-024

**Original IDs:** [ARC-STRAT-027](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L34)

**Title:** Unequal comparison costs

**Category:** Comparison

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped); adaptive_edge V1/V2

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: V1/V2 comparison embeds unequal execution friction. Exact authenticated user incident not established.

**Actual behavior:** Candidate removes arbitrary slippage difference in comparison. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Equal V1/V2 friction or separately justified measured fill improvement.

**Root cause:** Candidate removes arbitrary slippage difference in comparison

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/f8ef31de48c10d2f143691eeb96d9bb4c672e219); [ARC-STRAT-027](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L34)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Invalid model ranking (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Invalid model ranking.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Equal V1/V2 friction or separately justified measured fill improvement.

**Current state:** #831 source correction; frozen identical inputs/costs unverified. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Equal V1/V2 friction or separately justified measured fill improvement. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-027: P1 — CONFIRMED-SOURCE — Adaptive Edge V2 applies half the requested slippage relative to baseline (`eff_slippage = req.slippage_points * 0.5`); V1/V2 improvement includes a changed cost assumption, not just a changed strategy. — Use equal friction and execution assumptions for V1 vs V2, then separately evaluate fill improvement with actual spread/quotes.

</details>

## ARC-RCA-025 — SuperTrend economic evidence

**Canonical issue ID:** ARC-RCA-025

**Original IDs:** [ARC-STRAT-029](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L36), [ST-02](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L162)

**Title:** SuperTrend economic evidence

**Category:** Economics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite / supertrend; tested long-option wrapper

**Affected components:** [docs/operations/supertrend_mode_sweep_2026-10-22.json](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/supertrend_mode_sweep_2026-10-22.json)

**User symptom:** Potential: Previously tested strategy loses OOS. Exact authenticated user incident not established.

**Actual behavior:** Historical 0/60 positive OOS option configs; Oct underlying mode report negative; no universal causal proof. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Revalidate tested wrapper on genuine historical premiums and frozen holdout.

**Root cause:** Historical 0/60 positive OOS option configs; Oct underlying mode report negative; no universal causal proof

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [docs/operations/supertrend_mode_sweep_2026-10-22.json](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/supertrend_mode_sweep_2026-10-22.json); [ARC-STRAT-029](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L36), [ST-02](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L162)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Potential negative expectancy (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Potential negative expectancy.

**Dependencies:** W5: W0–W4 for relevant strategy.

**Acceptance criteria:** Revalidate tested wrapper on genuine historical premiums and frozen holdout.

**Current state:** Historical; corrected actual option replay unavailable. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Revalidate tested wrapper on genuine historical premiums and frozen holdout. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-029: P1 — HISTORICAL RESEARCH EVIDENCE — June 2026 SuperTrend option study: **0/60 distinct configurations** had positive out-of-sample net performance; reported full-history gains were IV/regime sensitive. This shows no established OOS edge in the **tested options wrapper** — not that every conceivable SuperTrend variant fails. — Halt profitability claims for that configuration; separately test market-realistic option premium and risk-matched baseline, OOS windows and costs.
- ST-02: P1 — Trader — Defaults + "Production Preset" buy options although own study shows 0/60 OOS net-positive — `schemas.py:567-574, 698-735`; `TradingModeControls.tsx:458-470`; `docs/kite_st_permutation_backtest.md:18-29`; disclosure only `HelpPane.tsx:54` — Inferred — Show the evidence line in the ALGO-arm and preset modals; rename preset docstring/claims; consider defaulting vehicle to deep-ITM/futures — S

</details>

## ARC-RCA-026 — Adaptive Edge economic evidence

**Canonical issue ID:** ARC-RCA-026

**Original IDs:** [ARC-STRAT-030](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L37)

**Title:** Adaptive Edge economic evidence

**Category:** Economics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** adaptive_edge, native research

**Affected components:** [docs/strategy/adaptive-edge/F102_CALIBRATION_RESULT.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/adaptive-edge/F102_CALIBRATION_RESULT.md)

**User symptom:** Potential: No eligible directional calls in tested setups. Exact authenticated user incident not established.

**Actual behavior:** Historical F102 zero calls and below-majority accuracy; current validity unknown. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** F102 zero directional calls; preserve gate, test authentic labels/features.

**Root cause:** Historical F102 zero calls and below-majority accuracy; current validity unknown

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [docs/strategy/adaptive-edge/F102_CALIBRATION_RESULT.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/adaptive-edge/F102_CALIBRATION_RESULT.md); [ARC-STRAT-030](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L37)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Correct safety/economic refusal possible (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Correct safety/economic refusal possible.

**Dependencies:** W5: W0–W4 for relevant strategy.

**Acceptance criteria:** F102 zero directional calls; preserve gate, test authentic labels/features.

**Current state:** Historical; archived simulation, no promotion. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: F102 zero directional calls; preserve gate, test authentic labels/features. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-030: P1 — HISTORICAL RESEARCH EVIDENCE — August 2026 Adaptive Edge F-102 calibration: **zero directional calls** in both recorded runs, accuracy below majority-class baseline. This explains **correctly blocked** entry decisions for the tested model/horizon; no evidence supports loosening the conservative-EV gate. — Preserve eligibility gate; investigate feature fidelity, labels, horizon and trade-premium excursion probabilities with prospective data.

</details>

## ARC-RCA-027 — Snapback swing economic evidence

**Canonical issue ID:** ARC-RCA-027

**Original IDs:** [ARC-STRAT-031](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L38)

**Title:** Snapback swing economic evidence

**Category:** Economics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** snapback swing separately from shorter lanes

**Affected components:** [docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md)

**User symptom:** Potential: Modeled gains not authoritative evidence. Exact authenticated user incident not established.

**Actual behavior:** 198 modeled OOS, 13.05% DD; insufficient independent sample. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** 198 modelled trades/13.05% DD insufficient for policy; separate lanes.

**Root cause:** 198 modeled OOS, 13.05% DD; insufficient independent sample

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md); [ARC-STRAT-031](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L38)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unverified economics (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Unverified economics.

**Dependencies:** W5: W0–W4 for relevant strategy.

**Acceptance criteria:** 198 modelled trades/13.05% DD insufficient for policy; separate lanes.

**Current state:** Historical; actual observed option/futures paired evidence needed. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: 198 modelled trades/13.05% DD insufficient for policy; separate lanes. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-031: P1 — HISTORICAL RESEARCH EVIDENCE — October 2026 Snapback OOS restatement: 198 modelled trades and 13.05% drawdown; did not meet predeclared 300 authoritative trades and ≤10% MTM drawdown release criteria. — Do not equate modelled historical P&L with certified real fills; gather authoritative paper/shadow/broker evidence, risk-match and reconcile.

</details>

## ARC-RCA-028 — Snapback day controls

**Canonical issue ID:** ARC-RCA-028

**Original IDs:** [ARC-STRAT-032](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L39), [SG-01](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L75)

**Title:** Snapback day controls

**Category:** Risk

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** snapback non-swing

**Affected components:** [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py)

**User symptom:** Potential: Local day limit/cooldown can omit exits. Exact authenticated user incident not established.

**Actual behavior:** Candidate splits opened_today and closed_today, prior extracted cross-day defect. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** New dispatcher calls scalp_day_blockers; seven same-day/boundary tests pass; two cross-day tests fail. Trace all downstream controls and recovery.

**Root cause:** Candidate splits opened_today and closed_today, prior extracted cross-day defect

**Contributing factors:** Related evidence subcases CV-19. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** SOURCE CORRECTION; extracted tests FAIL at master baseline; current source status separately below.

**Code references:** [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/f8ef31de48c10d2f143691eeb96d9bb4c672e219); [ARC-STRAT-032](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L39), [SG-01](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L75)

**Test evidence:** See exact source or local test status of CV-19 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Excess risk/entry frequency (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Excess risk/entry frequency.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** New dispatcher calls scalp_day_blockers; seven same-day/boundary tests pass; two cross-day tests fail. Trace all downstream controls and recovery.

**Current state:** #831 source correction; exact broker/account interaction unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: New dispatcher calls scalp_day_blockers; seven same-day/boundary tests pass; two cross-day tests fail. Trace all downstream controls and recovery. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-032: P1 — HISTORICAL AUDIT, REVALIDATE — 13-Nov audit observed Snapback scalp settings advertised as live limits but only enforced in its backtest path, plus 5% configurable scalp risk versus documented 2% product cap. Current deployed state is **unknown**, and current source must be independently retraced before calling this still open. — Re-audit exact live enforcement paths and risk gates; eliminate unbound knobs or disable them with explicit settings scope.
- SG-01: P1 — Trader/Dev — Scalp "Daily loss limit", "Daily trade limit", "Entry cooldown" (`SnapbackScalpSettings.tsx:29-31`) are only applied in the backtest loop (`engines/snapback/intraday.py:412-421`); no consumer in `services/snapback_dispatcher.py`, `snapback_plan_producer.py`, `snapback_live_*`; readiness reports `max_daily_loss_pct: cfg.scalp_daily_loss_pct` (`api/v1/endpoints/config.py:909`). Live relies only on the account-wide breaker. — Inferred (rg-verified absence)

</details>

## ARC-RCA-029 — Snapback risk cap

**Canonical issue ID:** ARC-RCA-029

**Original IDs:** [ARC-STRAT-032](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L39), [SG-02](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L76)

**Title:** Snapback risk cap

**Category:** Risk

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** snapback scalp/intraday/overnight

**Affected components:** [backend/app/engines/snapback/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/config.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx)

**User symptom:** Potential: Risk % and actual capital may diverge. Exact authenticated user incident not established.

**Actual behavior:** Baseline shared MAX_RISK_PCT used; actual broker capital/hedge sizing and cap unverified. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Shared MAX_RISK_PCT now used in backend; verify UI, effective capital and admission.

**Root cause:** Baseline shared MAX_RISK_PCT used; actual broker capital/hedge sizing and cap unverified

**Contributing factors:** Related evidence subcases CV-05, CV-19. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** SOURCE CORRECTION; unverified at master baseline; current source status separately below.

**Code references:** [backend/app/engines/snapback/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/config.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx); [ARC-STRAT-032](https://github.com/nageshmadaram/sterling/blob/a47d6ddc2928ab519724a0af93ed62f754de36a9/docs/qa/2026-11-25/arc-strategy-engine-root-causes-addendum.md#L39), [SG-02](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L76)

**Test evidence:** See exact source or local test status of CV-05, CV-19 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Excess planned risk (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Excess planned risk.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Shared MAX_RISK_PCT now used in backend; verify UI, effective capital and admission.

**Current state:** Source correction noted; no verified integrated outcome. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Shared MAX_RISK_PCT now used in backend; verify UI, effective capital and admission. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ARC-STRAT-032: P1 — HISTORICAL AUDIT, REVALIDATE — 13-Nov audit observed Snapback scalp settings advertised as live limits but only enforced in its backtest path, plus 5% configurable scalp risk versus documented 2% product cap. Current deployed state is **unknown**, and current source must be independently retraced before calling this still open. — Re-audit exact live enforcement paths and risk gates; eliminate unbound knobs or disable them with explicit settings scope.
- SG-02: P1 — Trader — `scalp_risk_pct` accepts 0.01–5% (`engines/snapback/config.py:698`, UI max 5 `SnapbackScalpSettings.tsx:25`) against the 2% product cap; sized off typed `capital_inr`, not broker equity (`intraday.py:218-219`). — Inferred

</details>

## ARC-RCA-030 — SuperTrend calibration close

**Canonical issue ID:** ARC-RCA-030

**Original IDs:** [ST-01](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L161)

**Title:** SuperTrend calibration close

**Category:** Calibration

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite / supertrend all modes

**Affected components:** [backend/app/services/kite_engine/execution_lifecycle.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/execution_lifecycle.py); [backend/app/services/calibration.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/calibration.py)

**User symptom:** Potential: Closed trade omitted from calibration. Exact authenticated user incident not established.

**Actual behavior:** Source now calls calibration but CV-10 crash gap, SQLite failure false success and duplicate record boundary. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Journal close invokes record_calibration; prove crash-safe exactly-once and partial-fill reconciliation.

**Root cause:** Source now calls calibration but CV-10 crash gap, SQLite failure false success and duplicate record boundary

**Contributing factors:** Related evidence subcases CV-09, CV-10. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** SOURCE CORRECTION; unverified at master baseline; current source status separately below.

**Code references:** [backend/app/services/kite_engine/execution_lifecycle.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/execution_lifecycle.py); [backend/app/services/calibration.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/calibration.py); [ST-01](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L161)

**Test evidence:** See exact source or local test status of CV-09, CV-10 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Biased learning and risk sizing (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Biased learning and risk sizing.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Journal close invokes record_calibration; prove crash-safe exactly-once and partial-fill reconciliation.

**Current state:** Conditional local tests reproduced; durable close event required. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Journal close invokes record_calibration; prove crash-safe exactly-once and partial-fill reconciliation. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-01: P1 — Dev — `record_trade()` skipped for journal-owned live/sim closes (invariant FAIL) — `execution_lifecycle.py:613-619` sets `CLOSED` directly; `monitor.py:379-382` routes live/sim postbacks there first; only `positions.close` calls `_record_calibration` (`positions.py:526-547`); exit price unknown also skips (`calibration.py:180`, `monitor.py:1494`) — Inferred (static; no calibration reference in `execution_lifecycle.py`) — Call `positions._record_calibration(p, entry_px, avg_exit)` in the close branch (or route through `positions.close`); test via `consume_order` — S

</details>

## ARC-RCA-031 — Simulation equity

**Canonical issue ID:** ARC-RCA-031

**Original IDs:** [ST-03](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L163)

**Title:** Simulation equity

**Category:** Simulation

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** sterling-kite / supertrend and shared virtual account

**Affected components:** [backend/app/services/simulation](https://github.com/nageshmadaram/sterling/tree/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/simulation)

**User symptom:** Potential: Previous-day losses ignored by simulated equity/breaker. Exact authenticated user incident not established.

**Actual behavior:** Historical static opening balance issue; current exact path not fully revalidated. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Multi-day loss carry, equity and breaker tests.

**Root cause:** Historical static opening balance issue; current exact path not fully revalidated

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/simulation](https://github.com/nageshmadaram/sterling/tree/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/simulation); [ST-03](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L163)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Simulation overstates risk capacity (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Simulation overstates risk capacity.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Multi-day loss carry, equity and breaker tests.

**Current state:** Historical; actual day-boundary tests outstanding. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Multi-day loss carry, equity and breaker tests. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-03: P1 — Trader/Dev — Simulation drawdown breaker ignores prior days' losses — sim `opening_balance` = static capital (`virtual_exchange.py:707`, `ledger.py:536`) → `account_equity_inr` `service.py:632-638` — Inferred — Report start-of-day cash (snapshot) as `opening_balance` in `VirtualExchange.margins` — S

</details>

## ARC-RCA-032 — Risk UI cap

**Canonical issue ID:** ARC-RCA-032

**Original IDs:** [ST-04](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L164)

**Title:** Risk UI cap

**Category:** UI/risk

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** sterling-kite / supertrend

**Affected components:** [frontend/src/components/kite/TradeRulesPanels.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/TradeRulesPanels.tsx)

**User symptom:** Potential: UI accepts risk value backend clamps. Exact authenticated user incident not established.

**Actual behavior:** Historical 25% UI versus 2% backend; current field values not rechecked in this turn. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Current frontend bounds vs backend; honest normalization.

**Root cause:** Historical 25% UI versus 2% backend; current field values not rechecked in this turn

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [frontend/src/components/kite/TradeRulesPanels.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/TradeRulesPanels.tsx); [ST-04](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L164)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misleading configuration (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Misleading configuration.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Current frontend bounds vs backend; honest normalization.

**Current state:** Historical, not current confirmed issue. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Current frontend bounds vs backend; honest normalization. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-04: P2 — User — Risk % input allows up to 25 %; backend silently clamps to 2 % — `TradeRulesPanels.tsx:391` vs `schemas.py:616-631` — Inferred — `max={2}`, `step={0.1}`, inline "max 2 %" — S

</details>

## ARC-RCA-033 — Fill-envelope risk

**Canonical issue ID:** ARC-RCA-033

**Original IDs:** [ST-05](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L165)

**Title:** Fill-envelope risk

**Category:** Risk

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** sterling-kite / supertrend; shared cap CV-05/21/22

**Affected components:** [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/service.py); [backend/app/services/kite_engine/sizing.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/sizing.py); [backend/app/services/shared_risk.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/shared_risk.py)

**User symptom:** Potential: Final fill budget may exceed effective selected allocation. Exact authenticated user incident not established.

**Actual behavior:** Candidate envelope; shared INR-derived rate can replace lower percentage; distinct commitment bases. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Effective allocated risk and INR cap at actual fill limit.

**Root cause:** Candidate envelope; shared INR-derived rate can replace lower percentage; distinct commitment bases

**Contributing factors:** Related evidence subcases CV-04, CV-05, CV-21, CV-22. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED mechanism; exposure unverified at master baseline; current source status separately below.

**Code references:** [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/service.py); [backend/app/services/kite_engine/sizing.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/sizing.py); [backend/app/services/shared_risk.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/shared_risk.py); [ST-05](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L165)

**Test evidence:** See exact source or local test status of CV-04, CV-05, CV-21, CV-22 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Unexpected planned loss budget (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Unexpected planned loss budget.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Effective allocated risk and INR cap at actual fill limit.

**Current state:** Partial source correction; policy precedence unresolved. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Effective allocated risk and INR cap at actual fill limit. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-05: P2 — Trader — Live fill-envelope risk check uses raw `cfg.risk_pct` × full F&O capital, looser than sizing when an allocation / per-trade INR is set — `service.py:1473` vs `shared_risk.py:150-166` — Inferred — Reuse `(capital, effective_risk_pct)` from `sizing_inputs` — S

</details>

## ARC-RCA-034 — Manual daily loss

**Canonical issue ID:** ARC-RCA-034

**Original IDs:** [ST-06](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L166)

**Title:** Manual daily loss

**Category:** Risk

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** sterling-kite / supertrend manual BUY

**Affected components:** [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/service.py)

**User symptom:** Potential: Manual entry risk can omit open MTM. Exact authenticated user incident not established.

**Actual behavior:** Candidate adds realized plus MTM check; actual freshness/account loss enforcement not proven. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Open MTM threshold with separate account guard verification.

**Root cause:** Candidate adds realized plus MTM check; actual freshness/account loss enforcement not proven

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED mechanism; exposure unverified at master baseline; current source status separately below.

**Code references:** [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/service.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/861c05c1fcdf63112bfc9facca635c5bb11a5e6e); [ST-06](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L166)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Excess daily risk (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Excess daily risk.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Open MTM threshold with separate account guard verification.

**Current state:** #833 source correction; full runtime proof pending. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Open MTM threshold with separate account guard verification. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-06: P2 — Trader — Manual live BUY daily-loss % check is realized-only — `service.py:398-400` vs auto `:1103-1116` — Inferred — Add `open_mtm_inr`/`refresh_open_mtm` as in `_cb` — S

</details>

## ARC-RCA-035 — Documentation drift

**Canonical issue ID:** ARC-RCA-035

**Original IDs:** [ST-07](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L167)

**Title:** Documentation drift

**Category:** Documentation

**Priority:** P3

**Severity rationale:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established.

**Affected strategies:** sterling-kite / supertrend simulation

**Affected components:** [docs/design/SIMULATION_MODE.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/design/SIMULATION_MODE.md); [docs/ai/rules.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/ai/rules.md)

**User symptom:** Potential: Documentation differs from actual controls. Exact authenticated user incident not established.

**Actual behavior:** Historical sweep, kill switch and daily-loss descriptions. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Reconcile current sweep and sim kill-switch semantics.

**Root cause:** Historical sweep, kill switch and daily-loss descriptions

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [docs/design/SIMULATION_MODE.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/design/SIMULATION_MODE.md); [docs/ai/rules.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/ai/rules.md); [ST-07](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L167)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Operator misunderstanding (potential unless separately observed).

**Risk exposure:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established. Operator misunderstanding.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Reconcile current sweep and sim kill-switch semantics.

**Current state:** Historical; actual state/config readback needed. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Reconcile current sweep and sim kill-switch semantics. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-07: P2 — Dev — Docs drift: sensitivity sweep "runs at startup and weekly"; `evaluate()` singletons; SIM doc says global kill switch never applies to sim; schema comment says daily loss is realized-only — `docs/ai/rules.md:113-130`; `docs/design/SIMULATION_MODE.md:150` vs `test_tenancy_control.py:146`; `schemas.py:601-604` — Verified (read) — Rewrite those sections to match code — S

</details>

## ARC-RCA-036 — Entry refusals

**Canonical issue ID:** ARC-RCA-036

**Original IDs:** [ST-08](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L168), [SG-05](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L79)

**Title:** Entry refusals

**Category:** Eligibility

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified simulation

**Affected components:** [backend/app/services/safety_supervisor.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/safety_supervisor.py); [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py)

**User symptom:** Potential: Configured strategy refuses entry. Exact authenticated user incident not established.

**Actual behavior:** Historical halt/flags may be correct; actual state not read. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Read flags and account state; do not bypass intended protections.

**Root cause:** Historical halt/flags may be correct; actual state not read

**Contributing factors:** Related evidence subcases CV-24. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED flag check; runtime unknown at master baseline; current source status separately below.

**Code references:** [backend/app/services/safety_supervisor.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/safety_supervisor.py); [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py); [ST-08](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L168), [SG-05](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L79)

**Test evidence:** See exact source or local test status of CV-24 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Misdiagnosis of deliberate protection (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Misdiagnosis of deliberate protection.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Read flags and account state; do not bypass intended protections.

**Current state:** Runtime unknown; preserve controls. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Read flags and account state; do not bypass intended protections. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-08: P2 — Trader/Ops — Root control-plane row HALTED (`kill_switch`) ⇒ every entry, live and Simulation, refused today — `evidence/state-snapshot-start.json` (`global/default/default` HALTED); `live_safety.py:378-421` — Verified (snapshot) — Surface "Global kill switch ON" (not "legacy uid") on Sim + Live headers — S
- SG-05: P2 — Dev — Simulation Snapback AUTO blocked by `kill_switch` when `STERLING_LIVE_EXECUTION` is off — no sim exception (`snapback_dispatcher.py:163-164`), unlike the evidence gate (`:133-135`). — Inferred

</details>

## ARC-RCA-037 — Simulation risk parity

**Canonical issue ID:** ARC-RCA-037

**Original IDs:** [ST-09](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L169)

**Title:** Simulation risk parity

**Category:** Simulation

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified verified sim

**Affected components:** [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [backend/app/services/simulation](https://github.com/nageshmadaram/sterling/tree/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/simulation)

**User symptom:** Potential: Sim risk and lot caps can differ from live. Exact authenticated user incident not established.

**Actual behavior:** Historical skipped day-one envelope/unknown equity; current end-to-end parity unknown. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Same effective risk, unknown equity fail-safe and zero real egress.

**Root cause:** Historical skipped day-one envelope/unknown equity; current end-to-end parity unknown

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [backend/app/services/simulation](https://github.com/nageshmadaram/sterling/tree/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/simulation); [ST-09](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L169)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** False simulation comparability (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. False simulation comparability.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Same effective risk, unknown equity fail-safe and zero real egress.

**Current state:** Historical; no real egress verification in current session. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Same effective risk, unknown equity fail-safe and zero real egress. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-09: P2 — Trader — Sim skips day-one envelope & live lot ceiling and trades without breaker when equity unreadable ⇒ sim sizes/P&L not comparable to live — `service.py:1054-1059, 1388-1395`; `execution_service.py:784` — Inferred — Apply envelope/lot ceiling to `is_simulated` clients too (virtual money) — M

</details>

## ARC-RCA-038 — Calibration isolation

**Canonical issue ID:** ARC-RCA-038

**Original IDs:** [ST-10](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L170)

**Title:** Calibration isolation

**Category:** Calibration

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite / supertrend live/sim and accounts

**Affected components:** [backend/app/services/calibration.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/calibration.py)

**User symptom:** Potential: Samples can mix across accounts or tracks. Exact authenticated user incident not established.

**Actual behavior:** Singleton storage/API lacks explicit uid/account/mode, CV-11. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Test tenant and simulation/live segregation.

**Root cause:** Singleton storage/API lacks explicit uid/account/mode, CV-11

**Contributing factors:** Related evidence subcases CV-11. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED interface; store impact unverified at master baseline; current source status separately below.

**Code references:** [backend/app/services/calibration.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/calibration.py); [ST-10](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L170)

**Test evidence:** See exact source or local test status of CV-11 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Biased estimates, policy ambiguity (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Biased estimates, policy ambiguity.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Test tenant and simulation/live segregation.

**Current state:** Source pooling confirmed; approved semantics/consumer impact unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Test tenant and simulation/live segregation. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-10: P2 — Dev — Calibration pool is global: all tenants and Simulation mixed — `positions.py:526-534`, `calibration.py:170-185` (no uid) — Inferred — Key trades by uid/mode or skip sim — S

</details>

## ARC-RCA-039 — Simulation alerts

**Canonical issue ID:** ARC-RCA-039

**Original IDs:** [ST-11](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L171)

**Title:** Simulation alerts

**Category:** Simulation

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** sterling-kite / supertrend simulated alert routes

**Affected components:** [backend/tests/unit/simulation/test_tenancy_alerts.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/unit/simulation/test_tenancy_alerts.py)

**User symptom:** Potential: Historical alert tests failed. Exact authenticated user incident not established.

**Actual behavior:** Historical fixture OperationalError; current tests unavailable. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Rerun historical tests with isolated fixture DB.

**Root cause:** Historical fixture OperationalError; current tests unavailable

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/tests/unit/simulation/test_tenancy_alerts.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/tests/unit/simulation/test_tenancy_alerts.py); [ST-11](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L171)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Missing/incorrect simulated alert behavior (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Missing/incorrect simulated alert behavior.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Rerun historical tests with isolated fixture DB.

**Current state:** Historical; fixture and isolation retest needed. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Rerun historical tests with isolated fixture DB. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-11: P2 — Dev — 2 failing sim alert tests — `tests/unit/simulation/test_tenancy_alerts.py:161,177` (`OperationalError` in `effective_targets`) — Verified (ran) — Create `telegram_user_alert_routes` in the test fixture / init path — S

</details>

## ARC-RCA-040 — Preset overwrite

**Canonical issue ID:** ARC-RCA-040

**Original IDs:** [ST-12](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L172)

**Title:** Preset overwrite

**Category:** Authoring

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite / supertrend

**Affected components:** [backend/app/api/v1/endpoints/kite_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/kite_engine.py); [frontend/src/components/kite/TradingModeControls.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/TradingModeControls.tsx)

**User symptom:** Potential: Preset changes more than reviewed. Exact authenticated user incident not established.

**Actual behavior:** Historical whole config replacement, preview subset. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Preview complete diff and CAS rollback.

**Root cause:** Historical whole config replacement, preview subset

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/kite_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/kite_engine.py); [frontend/src/components/kite/TradingModeControls.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/TradingModeControls.tsx); [ST-12](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L172)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unexpected strategy behavior (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Unexpected strategy behavior.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Preview complete diff and CAS rollback.

**Current state:** Historical; actual current revision/preview/rollback unverified. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Preview complete diff and CAS rollback. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-12: P2 — User — "Apply Production Preset" replaces the whole config but the modal lists 6 fields — `kite_engine.py:276-280`; `TradingModeControls.tsx:462-469` — Inferred — Merge preset over current config or list every changed field — S

</details>

## ARC-RCA-041 — Precheck identity

**Canonical issue ID:** ARC-RCA-041

**Original IDs:** [ST-13](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L173)

**Title:** Precheck identity

**Category:** Identity

**Priority:** P3

**Severity rationale:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified

**Affected components:** [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/service.py)

**User symptom:** Potential: Account or role evidence inconsistent. Exact authenticated user incident not established.

**Actual behavior:** Historical precheck omitted identity; canonical recheck exists; CV-12/18/22/23/24 boundaries. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Trace uid/account through all authorization checks.

**Root cause:** Historical precheck omitted identity; canonical recheck exists; CV-12/18/22/23/24 boundaries

**Contributing factors:** Related evidence subcases CV-12, CV-18, CV-22, CV-23, CV-24, CV-25, CV-27. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/service.py); [ST-13](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L173)

**Test evidence:** See exact source or local test status of CV-12, CV-18, CV-22, CV-23, CV-24, CV-25, CV-27 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Potential wrong-scope decisions (potential unless separately observed).

**Risk exposure:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established. Potential wrong-scope decisions.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Trace uid/account through all authorization checks.

**Current state:** Source reviews/conditional probes; no proven live cross-account action. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Trace uid/account through all authorization checks. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-13: P3 — Dev — `_cb` pre-check `assert_safe_to_trade` omits uid ⇒ checks root scope only (canonical re-checks per user) — `service.py:1421-1422` — Inferred — Pass `uid`/`account_id` — S

</details>

## ARC-RCA-042 — Heuristic score

**Canonical issue ID:** ARC-RCA-042

**Original IDs:** [ST-14](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L174)

**Title:** Heuristic score

**Category:** Diagnostics

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** sterling-kite / supertrend; opening-volume score

**Affected components:** [backend/app/engines/sterling_kite_engine/engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/sterling_kite_engine/engine.py); [backend/app/engines/opening_volume_decision.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/opening_volume_decision.py)

**User symptom:** Potential: Heuristic score appears probability. Exact authenticated user incident not established.

**Actual behavior:** Heuristic is not calibrated forecast. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Do not imply calibrated probability without evidence.

**Root cause:** Heuristic is not calibrated forecast

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/engines/sterling_kite_engine/engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/sterling_kite_engine/engine.py); [backend/app/engines/opening_volume_decision.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/opening_volume_decision.py); [ST-14](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L174)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misleading confidence (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Misleading confidence.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Do not imply calibrated probability without evidence.

**Current state:** Historical scope; truthful disclosure required. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Do not imply calibrated probability without evidence. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-14: P3 — Trader — "Score" 70–95 heuristic presented as conviction — `engine.py:137-165`; `SignalBoard.tsx:138` — Inferred — Rename "Setup quality (heuristic)" or remove — S

</details>

## ARC-RCA-043 — Risk attestation

**Canonical issue ID:** ARC-RCA-043

**Original IDs:** [ST-15](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L175)

**Title:** Risk attestation

**Category:** Authority

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified

**Affected components:** [backend/app/services/canonical_strategy_entry.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/canonical_strategy_entry.py); [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py)

**User symptom:** Potential: Risk approval mistaken for independent proof. Exact authenticated user incident not established.

**Actual behavior:** Self-issued attestation plus independent canonical gates; CV-22 exact binding review. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Independent constraints vs self-issued approval.

**Root cause:** Self-issued attestation plus independent canonical gates; CV-22 exact binding review

**Contributing factors:** Related evidence subcases CV-22. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/canonical_strategy_entry.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/canonical_strategy_entry.py); [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/execution_service.py); [ST-15](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-supertrend-and-invariants.md#L175)

**Test evidence:** See exact source or local test status of CV-22 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Incomplete risk evidence (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Incomplete risk evidence.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Independent constraints vs self-issued approval.

**Current state:** Source review; current auth bypass not demonstrated. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Independent constraints vs self-issued approval. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- ST-15: P3 — Dev — Canonical "risk approval" is self-issued by the engine (`approved=True`) — `canonical_entry.py:114-129` — Inferred — Document as attestation; keep independent shared-risk/envelope gates — S

</details>

## ARC-RCA-044 — Unbound scalp knobs

**Canonical issue ID:** ARC-RCA-044

**Original IDs:** [SG-03](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L77)

**Title:** Unbound scalp knobs

**Category:** Signals

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** snapback non-swing

**Affected components:** [backend/app/engines/snapback/intraday.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/intraday.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx)

**User symptom:** Potential: PCR/OI/VWAP toggles do not affect signal. Exact authenticated user incident not established.

**Actual behavior:** Candidate refuses unsupported filter configurations and hashes toggles. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Flip PCR/OI/VWAP switches in causal fixtures.

**Root cause:** Candidate refuses unsupported filter configurations and hashes toggles

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/engines/snapback/intraday.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/intraday.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/f8ef31de48c10d2f143691eeb96d9bb4c672e219); [SG-03](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L77)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Decorative settings / invalid parity (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Decorative settings / invalid parity.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Flip PCR/OI/VWAP switches in causal fixtures.

**Current state:** #831 explicit refusal source; not implemented filters. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Flip PCR/OI/VWAP switches in causal fixtures. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-03: P2 — User/Dev — PCR / OI-change / VWAP filter switches (`SnapbackScalpSettings.tsx:115-126`) have no implementation (`use_pcr_filter — use_oi_filter — use_vwap_filter` appear only in `engines/snapback/config.py:129-131`). — Inferred (rg)

</details>

## ARC-RCA-045 — ADX configuration

**Canonical issue ID:** ARC-RCA-045

**Original IDs:** [SG-04](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L78)

**Title:** ADX configuration

**Category:** Signals

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** snapback non-swing

**Affected components:** [backend/app/engines/snapback/intraday.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/intraday.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx)

**User symptom:** Potential: ADX threshold ineffective under toggle semantics. Exact authenticated user incident not established.

**Actual behavior:** Candidate makes effective legacy threshold explicit; tests added. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Boundary 24/25/40 under both toggle states.

**Root cause:** Candidate makes effective legacy threshold explicit; tests added

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/engines/snapback/intraday.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/intraday.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/f8ef31de48c10d2f143691eeb96d9bb4c672e219); [SG-04](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L78)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unexpected filter behavior (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Unexpected filter behavior.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Boundary 24/25/40 under both toggle states.

**Current state:** #831 candidate; exact threshold and UI validation unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Boundary 24/25/40 under both toggle states. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-04: P2 — Trader — "Maximum entry ADX" ignored when ≥25 unless the ADX toggle is on (`intraday.py:137`). — Inferred

</details>

## ARC-RCA-046 — Unsupported live settings

**Canonical issue ID:** ARC-RCA-046

**Original IDs:** [SG-06](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L80)

**Title:** Unsupported live settings

**Category:** Configuration

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** snapback

**Affected components:** [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py); [backend/app/services/snapback_readiness.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_readiness.py)

**User symptom:** Potential: Unsupported live settings look enabled. Exact authenticated user incident not established.

**Actual behavior:** Candidate dispatcher/readiness refusal; UI labels unsupported knobs. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Explicit capability rejection before activation.

**Root cause:** Candidate dispatcher/readiness refusal; UI labels unsupported knobs

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py); [backend/app/services/snapback_readiness.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_readiness.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/f8ef31de48c10d2f143691eeb96d9bb4c672e219); [SG-06](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L80)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unexpected refusal or research/live mismatch (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Unexpected refusal or research/live mismatch.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Explicit capability rejection before activation.

**Current state:** #831 partial; no runtime integration proof. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Explicit capability rejection before activation. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-06: P2 — User — Live-incompatible settings (`short_leg_delta`, `premium_trail_pct`, `exit_on_regime_flip`, `stop_mode=monitor`) look like normal knobs; consequence only appears later as a readiness blocker (`snapback_plan_producer.py:410-428`). — Inferred

</details>

## ARC-RCA-047 — Mode default/documentation

**Canonical issue ID:** ARC-RCA-047

**Original IDs:** [SG-07](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L81), [SG-08](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L82)

**Title:** Mode default/documentation

**Category:** Configuration

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** snapback lane specific

**Affected components:** [backend/app/engines/snapback/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/config.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx)

**User symptom:** Potential: Swing defaults bleed into scalp or documents omit modes. Exact authenticated user incident not established.

**Actual behavior:** Historical expiry defaults and docs mismatch; current lane registry five modes. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Separate expiry, timeframe and settings by lane.

**Root cause:** Historical expiry defaults and docs mismatch; current lane registry five modes

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/engines/snapback/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/config.py); [frontend/src/components/SnapbackScalpSettings.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/SnapbackScalpSettings.tsx); [SG-07](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L81), [SG-08](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L82)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Wrong expectation on horizon/expiry (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Wrong expectation on horizon/expiry.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Separate expiry, timeframe and settings by lane.

**Current state:** Source modes enumerated; current settings effective values unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Separate expiry, timeframe and settings by lane. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-07: P2 — Trader — Scalp form inherits swing expiry defaults 40–60 DTE (`SnapbackScalpSettings.tsx:41-42`). — Inferred
- SG-08: P3 — Docs — STRATEGIES.md:9 describes Snapback only as daily/after-close; scalp/intraday lanes and their weaker evidence are not mentioned. — Verified (read)

</details>

## ARC-RCA-048 — Gamma settings labels

**Canonical issue ID:** ARC-RCA-048

**Original IDs:** [SG-09](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L131)

**Title:** Gamma settings labels

**Category:** UI

**Priority:** P3

**Severity rationale:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established.

**Affected strategies:** gamma_move

**Affected components:** [frontend/src/components/kite/GammaMoveSettingsPanel.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/GammaMoveSettingsPanel.tsx)

**User symptom:** Potential: Reference jargon obscures settings. Exact authenticated user incident not established.

**Actual behavior:** Historical labels not trader-readable. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Trader-readable labels.

**Root cause:** Historical labels not trader-readable

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [frontend/src/components/kite/GammaMoveSettingsPanel.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/GammaMoveSettingsPanel.tsx); [SG-09](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L131)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Operator misconfiguration risk (potential unless separately observed).

**Risk exposure:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established. Operator misconfiguration risk.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Trader-readable labels.

**Current state:** Historical; actual current UI not rendered. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Trader-readable labels. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-09: P2 — User — Reference-spec letters/IDs in labels/hints (`GammaMoveSettings.tsx:154-207`) — Verified (read)

</details>

## ARC-RCA-049 — Gamma admission

**Canonical issue ID:** ARC-RCA-049

**Original IDs:** [SG-10](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L132), [SG-11](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L133)

**Title:** Gamma admission

**Category:** Admission

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** gamma_move live_breakout / closed_5m

**Affected components:** [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/gamma_move_runner.py)

**User symptom:** Potential: Quote/session/holiday admission uncertain. Exact authenticated user incident not established.

**Actual behavior:** Candidate book and session refusal; CV-04 stale after async funding. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Verify full downstream holiday, bid/ask spread, quote age and session gates.

**Root cause:** Candidate book and session refusal; CV-04 stale after async funding

**Contributing factors:** Related evidence subcases CV-04, CV-17, CV-21, CV-22. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL; current arm scope inspected at master baseline; current source status separately below.

**Code references:** [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/gamma_move_runner.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/861c05c1fcdf63112bfc9facca635c5bb11a5e6e); [SG-10](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L132), [SG-11](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L133)

**Test evidence:** See exact source or local test status of CV-04, CV-17, CV-21, CV-22 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Stale order evidence (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Stale order evidence.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Verify full downstream holiday, bid/ask spread, quote age and session gates.

**Current state:** #833 partial; final-send proof required. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Verify full downstream holiday, bid/ask spread, quote age and session gates. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-10: P2 — Docs/Trader — No session/holiday check in `arm` (`gamma_move_runner.py:595-704`) nor canonical layer; STRATEGIES.md:19-21 claims a canonical market-hours refusal — Inferred
- SG-11: P2 — Trader — No live bid/ask spread or quote-age check before the E1 limit buy (`arm` uses `sig.entry` only, `:703`) — Inferred

</details>

## ARC-RCA-050 — Gamma risk sizing

**Canonical issue ID:** ARC-RCA-050

**Original IDs:** [SG-12](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L134)

**Title:** Gamma risk sizing

**Category:** Risk

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** gamma_move

**Affected components:** [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/gamma_move_runner.py)

**User symptom:** Potential: Fixed lot size may exceed risk. Exact authenticated user incident not established.

**Actual behavior:** Candidate risk/spread/depth and funding envelope; CV-17 protection qty; CV-21 measurement. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Actual stop × quantity risk and costs within allocation.

**Root cause:** Candidate risk/spread/depth and funding envelope; CV-17 protection qty; CV-21 measurement

**Contributing factors:** Related evidence subcases CV-17, CV-21. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED fixed lots; downstream unknown at master baseline; current source status separately below.

**Code references:** [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/gamma_move_runner.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/861c05c1fcdf63112bfc9facca635c5bb11a5e6e); [SG-12](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L134)

**Test evidence:** See exact source or local test status of CV-17, CV-21 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Potential oversized exposure (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Potential oversized exposure.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Actual stop × quantity risk and costs within allocation.

**Current state:** #833 source correction, policy/actual fill proof unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Actual stop × quantity risk and costs within allocation. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-12: P2 — Trader — Fixed `execution_lots` sizing; per-trade ₹ risk never shown or capped by `risk_pct` (`:682`) — Inferred

</details>

## ARC-RCA-051 — Gamma diagnostics

**Canonical issue ID:** ARC-RCA-051

**Original IDs:** [SG-13](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L135)

**Title:** Gamma diagnostics

**Category:** Diagnostics

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** gamma_move

**Affected components:** [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/gamma_move_runner.py); [frontend/src/components/kite/board/GammaMoveBoard.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/board/GammaMoveBoard.tsx)

**User symptom:** Potential: Board and arm give different refusal reasons. Exact authenticated user incident not established.

**Actual behavior:** Historical hold gate argument mismatch; candidate uses recheck; exact user error unknown. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Consistent arm/board refusal reason.

**Root cause:** Historical hold gate argument mismatch; candidate uses recheck; exact user error unknown

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/gamma_move_runner.py); [frontend/src/components/kite/board/GammaMoveBoard.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/board/GammaMoveBoard.tsx); [SG-13](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L135)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misunderstood refusals (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Misunderstood refusals.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Consistent arm/board refusal reason.

**Current state:** Source follow-up required. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Consistent arm/board refusal reason. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-13: P3 — Dev — `arm` calls `hold_gate` without `live_enabled` (`:694` vs `:546`); live-flag message only shown on the board — Inferred

</details>

## ARC-RCA-052 — EMA economic disclosure

**Canonical issue ID:** ARC-RCA-052

**Original IDs:** [SG-15](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L170)

**Title:** EMA economic disclosure

**Category:** Economics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** ema_trend swing/intraday/scalping/ultra

**Affected components:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [docs/strategy/ema-trend/VALIDATION_REPORT.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/ema-trend/VALIDATION_REPORT.md)

**User symptom:** Potential: Paper strategy results may imply economic edge. Exact authenticated user incident not established.

**Actual behavior:** Historical negative/small sample, four exact modes now inventoried. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Measured negative/insufficient sample; current exact modes unknown.

**Root cause:** Historical negative/small sample, four exact modes now inventoried

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [docs/strategy/ema-trend/VALIDATION_REPORT.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/ema-trend/VALIDATION_REPORT.md); [SG-15](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L170)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unverified paper economics (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Unverified paper economics.

**Dependencies:** W5: W0–W4 for relevant strategy.

**Acceptance criteria:** Measured negative/insufficient sample; current exact modes unknown.

**Current state:** Historical; no corrected mode-specific evidence. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Measured negative/insufficient sample; current exact modes unknown. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-15: P2 — Trader — "Evidence remains inconclusive" vs measured negative backtest (`CERTIFICATION_AND_ECONOMIC_STATUS_20261027.md:14`) — Verified (read)

</details>

## ARC-RCA-053 — EMA risk units

**Canonical issue ID:** ARC-RCA-053

**Original IDs:** [SG-16](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L171)

**Title:** EMA risk units

**Category:** Risk/UI

**Priority:** P2

**Severity rationale:** Operator consistency, evidence presentation or secondary control semantics require validation.

**Affected strategies:** ema_trend

**Affected components:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/api/v1/endpoints/ema_trend.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/ema_trend.py)

**User symptom:** Potential: Fraction versus percent ambiguity. Exact authenticated user incident not established.

**Actual behavior:** Historical risk units issue; source config fractions constrained. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Percent/fraction round trip and boundaries.

**Root cause:** Historical risk units issue; source config fractions constrained

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/api/v1/endpoints/ema_trend.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/ema_trend.py); [SG-16](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L171)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Unexpected allocation/risk (potential unless separately observed).

**Risk exposure:** Operator consistency, evidence presentation or secondary control semantics require validation. Unexpected allocation/risk.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Percent/fraction round trip and boundaries.

**Current state:** Current UI round-trip unverified. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Percent/fraction round trip and boundaries. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-16: P3 — User — Risk inputs as decimal fractions (`EmaTrendSettings.tsx:15-25,138`) — Verified (read)

</details>

## ARC-RCA-054 — Snapback backup test

**Canonical issue ID:** ARC-RCA-054

**Original IDs:** [SG-18](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L22)

**Title:** Snapback backup test

**Category:** Tests

**Priority:** P3

**Severity rationale:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established.

**Affected strategies:** snapback

**Affected components:** [backend/app/services/snapback_backup.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_backup.py)

**User symptom:** Potential: Historical backup test failed. Exact authenticated user incident not established.

**Actual behavior:** Historical fixture/test problem, current cause not revalidated. Historical/original evidence follows under Root cause; current relevance limited by classification.

**Expected behavior:** Rerun fixture failure; retain fail-closed behavior.

**Root cause:** Historical fixture/test problem, current cause not revalidated

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** HISTORICAL at master baseline; current source status separately below.

**Code references:** [backend/app/services/snapback_backup.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_backup.py); [SG-18](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/audits/2026-11-13-e2e-audit/cards/strategy-others.md#L22)

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Recovery confidence gap (potential unless separately observed).

**Risk exposure:** Documentation, maintenance or scoped workflow evidence; escalate if runtime risk established. Recovery confidence gap.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Rerun fixture failure; retain fail-closed behavior.

**Current state:** Historical; actual backup/restore test outstanding. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Rerun fixture failure; retain fail-closed behavior. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

<details><summary>Original referenced evidence (historical context retained)</summary>

- SG-18: 

</details>

## ARC-RCA-055 — Price Rules edit

**Canonical issue ID:** ARC-RCA-055

**Original IDs:** New

**Title:** Price Rules edit

**Category:** Authoring

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** price_rules

**Affected components:** [backend/app/api/v1/endpoints/price_rules.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/price_rules.py); [backend/app/services/price_rules.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/price_rules.py); [frontend/src/components/kite/PriceRulesPanel.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/PriceRulesPanel.tsx)

**User symptom:** Potential: Cannot edit a drafted/paused rule. Exact authenticated user incident not established.

**Actual behavior:** Main lacks edit route; #833 adds revision-bound edit API/UI, CV-14/15/16 projection/revision issues. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Router has create, command, exit; no edit route. Verify immutable-plan versus versioned edit contract.

**Root cause:** Main lacks edit route; #833 adds revision-bound edit API/UI, CV-14/15/16 projection/revision issues

**Contributing factors:** Related evidence subcases CV-16. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED capability boundary at master baseline; current source status separately below.

**Code references:** [backend/app/api/v1/endpoints/price_rules.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/price_rules.py); [backend/app/services/price_rules.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/price_rules.py); [frontend/src/components/kite/PriceRulesPanel.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/PriceRulesPanel.tsx); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/861c05c1fcdf63112bfc9facca635c5bb11a5e6e); New

**Test evidence:** See exact source or local test status of CV-16 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Plan consistency and operator workflow (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Plan consistency and operator workflow.

**Dependencies:** W4: W0; W1–W3 semantics.

**Acceptance criteria:** Router has create, command, exit; no edit route. Verify immutable-plan versus versioned edit contract.

**Current state:** #833 source candidate, integration unverified. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Router has create, command, exit; no edit route. Verify immutable-plan versus versioned edit contract. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## ARC-RCA-056 — Unified capital and margin

**Canonical issue ID:** ARC-RCA-056

**Original IDs:** New

**Title:** Unified capital and margin

**Category:** Capital

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Simulation can enter without correct capital/margin. Exact authenticated user incident not established.

**Actual behavior:** #831 unlevered notional/premium reservation and fees; not observed margin; CV-21 risk measure distinctions. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Entry lot quantity lacks funding/margin reservation at inspected entry path. Test insufficient capital and gaps.

**Root cause:** #831 unlevered notional/premium reservation and fees; not observed margin; CV-21 risk measure distinctions

**Contributing factors:** Related evidence subcases CV-21. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); New

**Test evidence:** See exact source or local test status of CV-21 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Unrealistic exposure and returns (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Unrealistic exposure and returns.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Entry lot quantity lacks funding/margin reservation at inspected entry path. Test insufficient capital and gaps.

**Current state:** Partial source correction; actual margin model unavailable. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Entry lot quantity lacks funding/margin reservation at inspected entry path. Test insufficient capital and gaps. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## ARC-RCA-057 — Monte Carlo drawdown and dependence

**Canonical issue ID:** ARC-RCA-057

**Original IDs:** New

**Title:** Monte Carlo drawdown and dependence

**Category:** Statistics

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** All affected unified research strategies (supertrend, adaptive_edge, navigator, directional, mean_reversion; dedicated EMA path separately scoped)

**Affected components:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py)

**User symptom:** Potential: Monte Carlo understates DD or dependence. Exact authenticated user incident not established.

**Actual behavior:** Baseline excludes opening equity; candidate includes it and isolated RNG, IID remains assumption. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Five -10 losses on 100: reported 44.44% vs 50%. Include opening equity; block/cluster resampling or qualify IID.

**Root cause:** Baseline excludes opening equity; candidate includes it and isolated RNG, IID remains assumption

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** REPRODUCED extracted function at master baseline; current source status separately below.

**Code references:** [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/backtest/unified_engine.py); New

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Misleading tail estimates (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Misleading tail estimates.

**Dependencies:** W3: W0; W1/W2 before parity claim.

**Acceptance criteria:** Five -10 losses on 100: reported 44.44% vs 50%. Include opening equity; block/cluster resampling or qualify IID.

**Current state:** Prior extracted math reproduction; candidate source partial; clustered tests pending. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Five -10 losses on 100: reported 44.44% vs 50%. Include opening equity; block/cluster resampling or qualify IID. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## ARC-RCA-058 — Promotion governance

**Canonical issue ID:** ARC-RCA-058

**Original IDs:** New

**Title:** Promotion governance

**Category:** Governance

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified research

**Affected components:** [docs/evidence/PROMOTION_POLICY.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/PROMOTION_POLICY.md); [backend/app/services/release_entry_authority.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/release_entry_authority.py)

**User symptom:** Potential: Economic gates confused with current live authority. Exact authenticated user incident not established.

**Actual behavior:** Historical owner waiver; runtime canonical CI/flags/permissions and Snapback special evidence gate. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Owner waiver documented; current Snapback AUTO has promotion gate unless sim/waiver flag. Read actual flags.

**Root cause:** Historical owner waiver; runtime canonical CI/flags/permissions and Snapback special evidence gate

**Contributing factors:** Related evidence subcases CV-06, CV-24. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED policy distinction at master baseline; current source status separately below.

**Code references:** [docs/evidence/PROMOTION_POLICY.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/PROMOTION_POLICY.md); [backend/app/services/release_entry_authority.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/release_entry_authority.py); New

**Test evidence:** See exact source or local test status of CV-06, CV-24 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** False production readiness (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. False production readiness.

**Dependencies:** W0: W0 evidence scope.

**Acceptance criteria:** Owner waiver documented; current Snapback AUTO has promotion gate unless sim/waiver flag. Read actual flags.

**Current state:** Documented distinction, current runtime unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Owner waiver documented; current Snapback AUTO has promotion gate unless sim/waiver flag. Read actual flags. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## ARC-RCA-059 — Mode coverage

**Canonical issue ID:** ARC-RCA-059

**Original IDs:** New

**Title:** Mode coverage

**Category:** Inventory

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite, snapback, gamma_move, price_rules where shared authority applies; mode-specific reachability unverified all discovered strategy families

**Affected components:** [backend/app/core/lane_registry.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/lane_registry.py); [backend/app/core/release_scope.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py)

**User symptom:** Potential: Modes conflated or unsupported capabilities implied. Exact authenticated user incident not established.

**Actual behavior:** Tree inventory, 45 assessments now documented; CV-03/07 replay parity unresolved. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Registry declares five horizons each for Snapback and SuperTrend; map every mode independently.

**Root cause:** Tree inventory, 45 assessments now documented; CV-03/07 replay parity unresolved

**Contributing factors:** Related evidence subcases CV-02, CV-03, CV-07. Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** CONFIRMED inventory gap at master baseline; current source status separately below.

**Code references:** [backend/app/core/lane_registry.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/lane_registry.py); [backend/app/core/release_scope.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py); New

**Test evidence:** See exact source or local test status of CV-02, CV-03, CV-07 in linked verification documents; prior batches not rerun. No full integration pass.

**User impact:** Incorrect coverage/validation claims (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Incorrect coverage/validation claims.

**Dependencies:** W0: W0 evidence scope.

**Acceptance criteria:** Registry declares five horizons each for Snapback and SuperTrend; map every mode independently.

**Current state:** Inventory and mode axes documented; runtime registration and all combinations not verified. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Registry declares five horizons each for Snapback and SuperTrend; map every mode independently. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## ARC-RCA-060 — Inferred calibration fill

**Canonical issue ID:** ARC-RCA-060

**Original IDs:** New

**Title:** Inferred calibration fill

**Category:** Calibration

**Priority:** P1

**Severity rationale:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof.

**Affected strategies:** sterling-kite / supertrend

**Affected components:** [backend/app/services/kite_engine/positions.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/positions.py); [backend/app/services/calibration.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/calibration.py)

**User symptom:** Potential: Unknown actual stop fill used as proxy sample. Exact authenticated user incident not established.

**Actual behavior:** Earlier isolated tests show fallback to stop level, not authoritative execution. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Missing stop fill uses stop level; 4 isolated price tests pass intended mechanism; do not count inferred fill as authoritative.

**Root cause:** Earlier isolated tests show fallback to stop level, not authoritative execution

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** REPRODUCED extracted function behavior at master baseline; current source status separately below.

**Code references:** [backend/app/services/kite_engine/positions.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/kite_engine/positions.py); [backend/app/services/calibration.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/calibration.py); New

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Biased learning/price evidence (potential unless separately observed).

**Risk exposure:** Material functionality, fidelity or validation gap; actual incident/economic impact requires proof. Biased learning/price evidence.

**Dependencies:** W1: W0, coordinated W2 risk contract.

**Acceptance criteria:** Missing stop fill uses stop level; 4 isolated price tests pass intended mechanism; do not count inferred fill as authoritative.

**Current state:** Prior source-fragment behavior; current exact broker lineage unknown. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Missing stop fill uses stop level; 4 isolated price tests pass intended mechanism; do not count inferred fill as authoritative. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## ARC-RCA-061 — Cross-day loss and cooldown

**Canonical issue ID:** ARC-RCA-061

**Original IDs:** New

**Title:** Cross-day loss and cooldown

**Category:** Risk

**Priority:** P0

**Severity rationale:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm.

**Affected strategies:** snapback non-swing carry

**Affected components:** [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py)

**User symptom:** Potential: Yesterday-open today-close loss/cooldown omitted. Exact authenticated user incident not established.

**Actual behavior:** Baseline opening-date filter; candidate separates opened/closed today. Current register's new finding; see acceptance and candidate evidence.

**Expected behavior:** Prior-day opened, today closed non-swing position omitted by opening-date filter; 2 failed acceptance tests. Separate open-date trade count from close-date realized P&L/cooldown; trace wider account controls.

**Root cause:** Baseline opening-date filter; candidate separates opened/closed today

**Contributing factors:** Actual tenant, instrument, config, timing and downstream control evidence remain incomplete.

**Evidence classification:** REPRODUCED extracted function at master baseline; current source status separately below.

**Code references:** [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/snapback_dispatcher.py); [pinned candidate tree](https://github.com/nageshmadaram/sterling/tree/f8ef31de48c10d2f143691eeb96d9bb4c672e219); New

**Test evidence:** No independently executed new check for this record in this continuation; original/historical evidence retained.

**User impact:** Incorrect daily budget/cooldown (potential unless separately observed).

**Risk exposure:** Financial/data/authorization integrity may invalidate execution or financial evidence; not proof of present harm. Incorrect daily budget/cooldown.

**Dependencies:** W2: W0, coordinated W1 execution evidence.

**Acceptance criteria:** Prior-day opened, today closed non-swing position omitted by opening-date filter; 2 failed acceptance tests. Separate open-date trade count from close-date realized P&L/cooldown; trace wider account controls.

**Current state:** #831 source correction; earlier two acceptance failures not rerun exact repository. OPEN / HISTORICAL / UNVERIFIED as applicable; no verified closure.

**Resolution verification:** Run exact candidate and integrated negative/positive tests for: Prior-day opened, today closed non-swing position omitted by opening-date filter; 2 failed acceptance tests. Separate open-date trade count from close-date realized P&L/cooldown; trace wider account controls. Preserve provenance, compare current deployed state only through authenticated read-only evidence, independently review before closure.

## Coverage and limitations

61 records, 1342 requested fields, 78 unique original aliases. Structural completion is not verification completion. Candidate source changes and previous isolated probes do not close any issue. Some components are investigation anchors rather than exhaustively inspected current-source paths; historical source lines are explicitly preserved above. Current full regression, market replay, runtime, actual broker operations, authenticated Arc To-do readback and independent approval remain blocked or unverified. No executable changes, risk changes, merge or deployment.