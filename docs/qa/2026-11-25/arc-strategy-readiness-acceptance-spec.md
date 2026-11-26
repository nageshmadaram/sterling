# Arc — Strategy reliability, execution parity and evidence acceptance specification

**Audit date:** 2026-11-25  
**Baseline reviewed:** `b535eca9bbcfc840f6f421404b0b447d9b925552`  
**Type:** implementation-ready **requirements and acceptance contract only**. **No fixes or production actions are requested by this document.**  
**Authoritative issue list:** `docs/qa/2026-11-25/arc-master-strategy-issue-register.md`.

## 0. Success is two different questions

**Operationally correct** means the same versioned rules produce deterministic causal signals; eligible orders/positions are tied to immutable author, account, instrument, and time; risk limits and protective exits are enforced; and fills/fees/realized+unrealized P&L reconcile. This is mandatory for ANY strategy.

**Economically validated** means the *specific strategy-mode-vehicle* passed predeclared unseen-data, costs, tail and forward fillability tests. Neither backtest success, software completeness, previous profits, UI readiness nor a high heuristic confidence score proves profitability. A losing but faithfully implemented strategy is **operationally correct but not economically validated**.

**Important governance detail:** `docs/evidence/PROMOTION_POLICY.md` explicitly says its research/economic certification gates were **waived by the owner for that release**, while safety, broker binding, capital/exposure caps and kill switch remain enforced. Therefore do not present those economic criteria as current hard runtime guards. The acceptance thresholds below are a proposed **strict audit/sign-off standard**; independently verify effective current policy/flags and obtain explicit authorization before changing gates or live trading behavior.

## 1. Reality inventory before diagnosis

Source `backend/app/core/release_scope.py` identifies four **potential live originator IDs**: `sterling-kite` (SuperTrend), `snapback` (Snapback), `gamma_move` (Gamma-Unwind), `price_rules` (Price Rules). It does **not** establish that any one is active, trading or authorized for a particular user right now.

First produce a read-only snapshot, per tenant/workspace/account and strategy **mode**:
- running/paused/disabled, LIVE vs simulation, originator ID, release commit, version/content hash, settings revision, symbols/contracts, timeframe, account/broker binding;
- data-source identity, most recent valid bars/ticks, exchange timezone, freshness and missing-data count;
- last signal + outcome `entered/blocked/failed/not_taken`, stable refusal reason and stage;
- open positions, broker orders and GTT/protective orders, fills, partials, pending exits, capital, drawdown and any unresolved exposure;
- kill switch, SAFE_MODE, live-entry permission, master AUTO, session/calendar, required grants and effective risk limits;
- last authoritative backtest, forward shadow, broker reconciliation and economic-gate verdict, **each tagged to exact strategy/mode/vehicle**.

**Unknown means unknown**. Never infer current deployment or order-state from a GitHub branch or an old audit.

## 2. Required platform contracts (G0–G9)

| Gate | Non-negotiable behavior | Specific acceptance checks |
|---|---|---|
| G0 — Provenance | Exact instrument token/venue/contract/expiry/timeframe and historical source; never synthetic or NIFTY proxy under a “real” label. | Known unavailable data returns typed failure; identical symbol and time range end-to-end; no fabricated candles/volume/timestamps; provenance is attached to every report. |
| G1 — Strategy authoring | Explicit strategy template vs configurable settings vs custom strategy; save, edit, validate, clone, compare versions, stage, publish, revert, read back. | Create/edit/update/delete/rollback tested under two tenants; persisted revision and checksum survive refresh/restart; stale concurrent updates reject without partial mutation. Never assume all engines support arbitrary custom strategies. |
| G2 — Deterministic signals | Pure causal closed-bar indicators; explicit lookbacks, versioned configuration, calendar and timezone normalization. | Replaying an identical frozen input produces identical signal IDs, bar timestamps and reasons; compare live/research implementations against the same reference vectors. |
| G3 — Eligibility + observability | Every signal is explicitly `entered`, `blocked`, `failed` or `not_taken`, with ordered eligibility checks and operator-readable explanations. | Verify signal-to-decision join by strategy version, instrument and bar; no invisible refusal; an unavailable/invalid data provider is not converted into a valid decision. |
| G4 — Execution lifecycle | Intent → admission → broker request → ack/unknown → partial fill → protected position → modify/exit → reconciled terminal state. | Duplicate/order-unknown retries do not create extra exposure; broker and paper paths each have exact authoritative journals; restart/reconnect handles stale and uncertain orders. |
| G5 — Stop and exit mechanics | Pre-trade risk, stop/target conflict, gap, partial quantity, GTT/monitor protection, manual exit and emergency exit have unambiguous ownership. | Worst-case OHLC ambiguity handled conservatively; trailing update never retroactively affects the same bar; tranche fees and quantities independently booked; exits remain possible when entries are disabled. |
| G6 — Risk sizing | Validate effective equity, account margin, stop distance, maximum allocated risk, lot/quantity bounds, fees and daily loss. | Broker/paper sizing parity under equivalent constraints; incorrect settings rejected transparently; no risk limit silently relaxed or misrepresented by UI. |
| G7 — Accounting and metrics | Every fill and fee belongs to a position, every open position contributes mark-to-market equity; finalized performance uses genuine chronology. | Cash + MTM + realized fees reconcile; terminal positions remain explicit; max drawdown uses total equity; Sharpe/Sortino annualization uses time-weighted sample; undefined ratios stay undefined. |
| G8 — Reproducible research | Historical data is genuine, fill simulator is causally consistent, costs and modelled option premium clearly distinguished, trials frozen. | Out-of-sample/walk-forward, controls/null baseline, regime segmentation, realistic 1×/2×/3× friction, confidence intervals and drawdown; adverse scenario and survivorship checks. |
| G9 — Release evidence | Verified exact-commit tests and read-only production safety checks; operator-controlled promotion. | No claim of live trading readiness without authenticated runtime receipts, broker reconciliation and approvals. Audit-only work never changes current SAFE_MODE, broker permission, kill switch, positions or existing orders. |

### Minimum economic standard for promotion review

Adopt **each lane independently** from `docs/evidence/PROMOTION_POLICY.md`: at least **60 complete observed sessions**, **300 authoritative paper/shadow/broker completed trades**, day-clustered **95% confidence interval lower bound above zero**, positive net expectancy under baseline, **2× and 3× costs**, positive expectancy excluding the best approximately 1% of trades, **MTM drawdown at most 10%** of allocated strategy capital, at least **95% quote/evidence coverage**, **zero unresolved exposure**, and exact frozen lane identity. Modelled OHLC-only trades **do not** count as authoritative executions. These numerical standards are the documented policy, **currently described as waived/advisory for the reviewed release**: this audit recommends using them for evidence-based approval, **not silently changing runtime policy**.

## 3. Strategy-by-strategy acceptance matrix

### S1. SuperTrend (`sterling-kite`)

**Contract to verify:** production three SuperTrend lines on completed Heikin-Ashi signals, while current unified research uses two SuperTrends plus EMA50. Confirm actual deployed mode, timeframes, bar closure and config. Live exit logic uses its own red-counter/trailing contract and is **not** the unified backtest's ATR target/trailing algorithm.

**Observed/source-linked gaps:** `ARC-STRAT-020` live/research mismatch; `ST-01` journal-close calibration gap; `ST-03` sim drawdown input; `ST-04..06` risk UI/envelope/manual daily loss; `ST-09` sim/live parity; `ST-10` cross-tenant calibration pool; `ST-12` whole-config preset overwrite; historical `ST-02/ARC-STRAT-029` economic failure for long options.

**Required proof:** compare at least one identical frozen dataset against production signal source and research replay, every entry refusal, next-bar timing, live red-counter exit, GTT protection, restart/partial fills, broker settlement and capital limits. Separately re-evaluate contract choice, IV, theta and liquidity on real option premiums. **Historical June OOS report says 0/60 tested long-option configs were net positive**; it is not safe to call these profitable.

### S2. Snapback Swing and S3. Snapback Scalp — **separate lanes**

**Contract to verify:** independent configuration, signal ownership, market/calendar, risk sizing, protective exits, evidence and promotion verdict per mode. Do not pool their trades or apply swing evidence to scalp.

**Gaps in 13-Nov historical audit requiring current-source/runtime revalidation:** scalp daily-loss/trade/cooldown controls appear backtest-only (`SG-01`); permitted `scalp_risk_pct` extends to 5% against stated 2% product cap (`SG-02`); PCR/OI/VWAP toggles appear unbound (`SG-03`); maximum ADX mode ambiguity (`SG-04`); simulated AUTO may be blocked by global kill switch (`SG-05`); misleading inactive knobs/swing defaults (`SG-06..08`).

**Required proof:** actual swing and scalp entry/exit per deterministic bar/quote; effective risk constraints for each lane; independent day resets; open-position stop and daily loss; broker/cash/MTM fills; complete lane-specific evidence. October historical Snapback restatement recorded 198 **modelled** OOS swing trades and 13.05% drawdown, failing documented 300 authoritative trades / ≤10% MTM limit. This is **not live profitability certification**.

### S4. Gamma-Unwind (`gamma_move`)

**Contract to verify:** gamma-state signal version, exact underlying and contract, quote/market-depth freshness, genuine calendar/expiry checks and order lifecycle. Gamma reference signals are not a substitute for executable market data.

**Historically identified gaps (`SG-09..13`):** technical reference IDs in settings, session/holiday check unclear in `arm`, no verified bid/ask spread/quote-age check before E1, fixed lots without visible ₹-risk bound, and inconsistent live-enabled blocking messages. Economic G7 evidence unverified; a one-trade favorable mode does not establish an edge.

**Required proof:** holiday/after-hours refusal, stale or missing bid/ask rejection, expiry/contract check, spread/slippage test, risk-based sizing, GTT/exit and journal reconciliation. Do not certify profitability until authoritative forward economic evidence exists.

### S5. Price Rules (`price_rules`)

**Contract to verify:** explicit user-configured trigger and comparator, plan revision/owner, one-shot entry, cancellation/pause, fill/partial, protective stop/target and percent exits.

**Specific source gap:** `backend/app/api/v1/endpoints/price_rules.py` offers `POST /plans`, `POST /plans/{rule_id}/command`, `POST /positions/{rule_id}/exit`, but **no route to edit existing plans** in this router. This does not prove other general strategy editors are absent. A trigger rule is **not inherently an alpha-generating strategy**.

**Required proof:** save and read back, intentionally test editing expectation/version/CAS, permission isolation, correct comparator on exact quotes, stale quote refusal, duplicate-trigger suppression, partial-exit quantity, fee/stop preservation, restart and broker reconciliation. Do not label a rule “profitable” merely because it fired correctly.

### S6. Adaptive Edge — **simulation/research only for ordinary users**

Current `release_scope.py` does not permit ordinary non-simulated `adaptive_edge` origination. Research `generate_strategy_signals` is a rolling high/low+VWAP/ATR surrogate; production-semantic research invokes `run_strategy_semantics_pipeline`. Do not compare these as one strategy without explicit parity evidence.

The historical F-102 calibration report records zero directional calls in both studied setups, with accuracy below the majority baseline. This can explain appropriate refusals from the conservative-EV gate. **Do not loosen the eligibility gate to force trades.** Require well-defined premium-excursion target-before-stop probabilities, quote-derived/order-flow feature quality, calibration and holdout results.

### S7. EMA Trend — **simulation-only**

Verify exact daily/weekly configuration and completed-bar lifecycle, staged/partial exits, stop ownership, version persistence and paper P&L. Do not present “live-readiness” UI as proof that an actual live originator is enabled. Archived/advisory lanes (Intraday, Opening Volume Leaders, Navigator) must be labelled **not eligible for normal live origination** unless explicit effective policy proves otherwise.

## 4. Required diagnostic case matrix

| Case | Expected result | Evidence |
|---|---|---|
| Provider offline / insufficient bars | **BLOCKED** with source-specific error; never fabricated backtest returns | Request/response, source availability, timestamps |
| Unsupported symbol / expired contract | **BLOCKED**; never unrelated NIFTY proxy | Exact token/venue/expiry resolution |
| Incomplete 5m/1h candle | No causal signal until completion | Signal bar-close time vs decision time |
| Stop and target both hit in an OHLC bar | Conservative/uncertain resolution; no manufactured favorable path | Event sequencing fixture |
| New trailing stop computed during a bar | Never retroactively applied earlier in same bar | Previous vs next-bar trail state |
| Partial fill or 50% profit exit | Correct remaining qty, separate fees, realized cash and open MTM | Fill journal and cash ledger |
| Order outcome unknown, broker restart | Reconcile, never blindly duplicate buy | Idempotency/order journal |
| Market closed, stale quotes, missing margin | Entry blocked, reason displayed, exits protected | Policy/refusal and GTT status |
| Simulation and live-like comparison | Same signal version and comparable risk bounds; no broker egress in sim | Exact config hashes and account traces |
| Modelled option premium | Research label only; cannot count as authoritative fill | Pricing-model metadata |
| Strategy configuration edited concurrently | Revision conflict, old version recoverable, no silent partial save | Before/after persisted config |
| Trade still open at backtest boundary | Unresolved position/MTM explicitly shown | Ending position state |
| Economic sample below promotion threshold | Reported as not validated, regardless of attractive in-sample P&L | Frozen lane and evidence policy |

## 5. Evidence artifact required for every strategy

Produce an immutable manifest:
```text
arc_strategy_id
strategy_mode / eligible_vehicle
user_id [redacted for exports] / workspace / account_id [redacted]
git_commit + strategy_version_hash + settings_revision
market_source + instrument_token + venue + contract_expiry
exchange_timezone + bar_time + decision_time + market_data_age
signal_id + signal_direction + confidence_type + reason
eligibility_verdict + exact blocker_reason + risk_budget + stop_distance
order_intent_id + broker_order_id [redacted] + ack/fill status
fill_time + fill_qty + price + slippage + transaction_costs
GTT/protective_order_id + status + trail revisions + exit reason
realized_pnl + mark_to_market_pnl + total_equity + drawdown
reconciliation_id + unresolved_exposure + data_coverage
research_dataset_hash + walk_forward_split + economic_gate_verdict
```

**Acceptance:** every row's identifiers connect the same actual strategy and contract through signal, risk, orders and cash. Redact credentials, personal IDs and full broker order identifiers in exported evidence. Missing fields must be `UNKNOWN`, not silently inferred.

## 6. Workstream order (documentation only until user directs implementation)

**Wave A — Identify the real active surface:** runtime/tenant/strategy-mode snapshot and genuine failed requests.  
**Wave B — Truth of research:** fix conceptual data/source, time, instrument, and model distinctions; define negative tests.  
**Wave C — Signal and order parity:** frozen strategy versions, deterministic signals, broker/paper reconciliation, all exit trajectories.  
**Wave D — P&L and risk:** open-position MTM, partial fills, friction, correct daily-loss accounting and per-instrument capital.  
**Wave E — Per-lane economics:** walk-forward OOS, sample counts, confidence, regime stress, authoritative forward evidence.  
**Wave F — UX and operator:** safe strategy authoring/versioning, blocked-reason clarity, explicit status, genuine Arc > To-do record.  
**Wave G — Release decision:** no inference of profitability from passing software tests; separately obtain explicit operator approval and exact-commit safety evidence.

## 7. Current audit status

- Source code and old evidence reviewed; core research vs live mismatches and historical economic deficiencies identified.
- Existing *unreleased* code-fix candidate `fix/arc-backtest-data-integrity-20261125` contains changes to the upstream data loader and API tests; **not executed or deployed here**. User requested **no further fixes**; this specification does not modify it.
- **Actual currently running strategies, existing positions, live Arc > To-do saves, broker fill receipts and current financial outcomes remain UNKNOWN** without authenticated Sterling runtime evidence.
- This document is the contract for what would make the whole fleet **testable and trustworthy**, not a guarantee that any lane can be profitably tuned.
