# Supertrend (`sterling-kite`) — strategy deep-dive, invariant checklist, simulation parity

Auditor: ST subagent · 2026-11-13 (market hours, read-only) · worktree `cool-hellman-f530fe` @ `b9798e50e`
Method: code reading (code-review-graph has no nodes for this worktree's `kite_engine`; fell back to `rg`/targeted reads; v3 modules read only at AST-located line ranges), fixture-only pytest, read-only start snapshot. No HTTP except none; no DB access.

---

## 1. Plain-English spec (≤10 lines)

1. Every hour (default "swing" mode, 60-min bars) Sterling looks at **finished** Heikin-Ashi candles of NIFTY/BANKNIFTY/SENSEX/… and selected stocks.
2. It draws three SuperTrend lines (21/1, 14/2, 7/3). When all three flip to the same colour, that is a signal (green → buy a call, red → buy a put).
3. If ALGO is on, it buys the option nearest the money that is not about to expire (skips contracts inside the T-1 expiry square-off window), only if the quote is liquid (spread ≤5 %, OI ≥500).
4. Size = the number of lots whose stop-loss would lose ≤ `risk_pct` (default 1 %, hard cap 2 %) of F&O capital, capped by `max_lots` (10) and, live, by the day-one lot ceiling.
5. Stop = the SuperTrend line translated into an option-premium level; a broker GTT holds it (`stop_mode` both/broker) and Sterling also watches ticks.
6. Exit = the stop trails as lines turn; first red line (`one_red`) or a stop breach sells; expiring contracts are sold T-1.
7. It refuses to trade: outside 09:15–15:30 IST or on a stale/forming bar; with no daily-loss limit or no broker stop (live); when the drawdown breaker is HALT/RESET; when today's realized + unrealized loss ≥ limit; on kill switch / SAFE_MODE / unreconciled orders; when the stop is missing or not below entry.
8. Honest caveat: the repo's own 7.5-year study found **buying options on this signal was not net-positive out of sample (0 of 60 configs)**; only the delta-1 (futures-like) version was modestly positive.

---

## 2. Code trace (entry → close)

| Step | Where (file:line) | Notes |
|---|---|---|
| Scan pass builds callback | `backend/app/services/kite_engine/service.py:2950` (`_make_place_cb` only if `supertrend_auto_entry_armed`, :948-955) | Preview scans pass `place_cb=None, close_feed=None` (:2858-2866) |
| Signal (finalized bars) | `scanner.py:1146-1149, 1245-1248, 1414-1415` (`us.finalized`, `drop_forming` :108); developing rows refused `service.py:909-911` | |
| Structural pre-checks | `service.py:972-1034` mode/timeframe, expiring legs, broker mode, unreconciled exits, `autoexec_preflight`, live stop_mode, live capital, live `max_daily_loss_pct` | |
| Drawdown breaker (first risk gate) | `service.py:1043-1066` → `state.drawdown_multiplier` `state.py:228-270` fed `account_equity_inr` `service.py:604-640` | |
| Session / freshness (1st) | `service.py:1090-1095` `entry_data_block_reason` :896-945 | |
| Daily loss (realized + MTM) | `service.py:1097-1123` | |
| Filters, vehicle, premium stop | `service.py:1125-1257` | |
| Sizing (risk_pct ≤2 %) | `service.py:1259-1343`, `shared_risk.sizing_inputs` `shared_risk.py:150-166`, `bounded_quantity` | |
| Liquidity gate | `service.py:1345-1365` | |
| DD warning downsize + correlation penalty | `service.py:1367-1383` | |
| Live initial lot ceiling | `service.py:1388-1395` (live only) | |
| No-stop-no-trade | `service.py:1410-1418` | |
| Safety admission #0 (pre) + idempotency | `service.py:1420-1427` (`assert_safe_to_trade` **without uid**, see ST-13) | |
| Live execution evidence | `service.py:1430-1443` | |
| Fresh capital evidence | `service.py:1444-1475`; canonical `execution_service.py:735-758` | |
| Session / freshness (2nd) | `service.py:1476-1480` | |
| Risk approval | `canonical_entry.py:114-129` (self-issued `approved=True`, validated `execution_service.py:536-563`) | ST-15 |
| Release scope / master live floor / egress / account binding | `execution_service.py:520-638` | live only |
| Safety admission #1 | `execution_service.py:683-692` (`SafetySupervisor.authorize`) | |
| Shared-risk refusal | `execution_service.py:764-777` | |
| Day-one exposure envelope | `execution_service.py:784-799` (`_is_paper is False` only) | |
| Idempotent order journal | `execution_service.py:801-861` (`order_journal.reserve` key excludes generation `order_journal.py:135-143`) | |
| Safety admission #2 (boundary) | `execution_service.py:892-911` + `before_send` :985-1031 | |
| Broker / sim client | `execution_service.py:1033-1044` under `canonical_broker_capability` | |
| Reconcile entry fill | live/sim: `register_pending` `service.py:1605-1641`, postback `execution_lifecycle.consume_order` :543; paper: `resolve_entry_fill` :1643-1666 | |
| Exit | `monitor._exit_position` → canonical REDUCE → postback | |
| Close | (a) `execution_lifecycle.py:613-619` sets `CLOSED` **directly**; (b) `monitor.py:633-635`, `monitor.py:1494`, `service.py:2117` call `positions.close` | ST-01 |
| `CalibrationService.record_trade()` | only from `positions.close` → `_record_calibration` `positions.py:526-534` → `calibration.record_position_close` (`calibration.py:170-185`) | ST-01 |

**Alternative entry paths (callers of `canonical_entry.submit_entry`)**: `service.py:279` (manual order, sim account), `service.py:435` (`_place_live_manual_buy`, user-initiated), `service.py:1554/1575` (`_cb`). No engine calls `client.place_order*` for SuperTrend; direct `place_order` calls in other modules (`gamma_move_runner.py:1910`, `intraday_runner.py:1053/1134`, `adaptive_edge_runner.py:1463`, `opening_volume_execution.py:195`, `order_router.py:382/395`) are outside SuperTrend and are refused at the transport unless they hold `canonical_broker_capability` (`execution_service.py:962-1038`, `snapback_family_mode.py:5`). Manual paths are *not* `_cb` and skip the drawdown breaker by design (manual ≠ auto) — see ST-06 for the daily-loss difference.

---

## 3. Invariant checklist (CLAUDE.md §C)

| # | Invariant | Result | Evidence | Test(s) |
|---|---|---|---|---|
| 1 | Entry path is `_make_place_cb._cb`; no hidden auto-entry path | **PASS** | only auto caller `service.py:2950`; other `submit_entry` callers are manual (`:279`, `:435`) | `test_directional_exec.py::test_unknown_broker_mode_blocks_before_any_order_work`, `::test_live_entry_is_reserved_before_send_and_duplicate_signal_cannot_resend` (pass) |
| 2 | Correlation fed finalized 1H closes, ≤1/bar (`bar_ts_ms`), every scan pass | **PASS** | `state.py:465-475`; `scanner.py:86-105` (`hourly_close`), feeds at `:1148/:1247/:1414` after `us.finalized`; quote fallback never fed (`:1244-1246`); preview passes deliberately not fed (`service.py:2864`) | `test_risk_limits.py::test_correlation_feed_ignores_repeated_bar`, `tests/test_correlation.py` (pass) |
| 3a | `DrawdownCircuitBreaker.update()` FIRST in `_cb` | **PASS (qualified)** | first *risk* gate `service.py:1043-1066`; preceded only by structural refusals `:972-1034` (no state update when those refuse) | `test_directional_exec.py::test_breaker_runs_before_sizing_and_liquidity` (pass) |
| 3b | Fed account equity, never F&O margin | **PASS live / FAIL-ish sim** | `service.py:604-640` opening+payin−payout+realized+MTM(+carried). Sim reports `opening_balance` = static virtual capital (`virtual_exchange.py:707`, `ledger.py:536`) → ST-03 | `test_risk_limits.py::test_account_equity_uses_opening_balance_not_margin`, `test_directional_exec.py::test_breaker_is_fed_equity_not_blocked_margin`, `test_risk_session_rules_20261101.py::test_flat_overnight_option_carry_is_flat_equity` (pass) |
| 3c | HALT/RESET blocks; latch | **PASS** | `state.py:255-270`, `service.py:1062-1066` | `test_directional_exec.py::test_breaker_halts_after_drawdown`, `test_kite_engine_risk_persistence.py::test_latched_halt_cannot_self_clear_on_equity_recovery` (pass) |
| 3d | `wire_risk_infra` default True | **PASS** | `schemas.py:608`; one-time migration `state.py:61-82`; live with it off refused `service.py:1044-1047` | `test_risk_limits.py::test_wire_risk_infra_defaults_on` (pass) |
| 4a | Daily loss = realized + unrealized MTM, blocks entries | **PASS (auto)** / partial manual | `_cb` `service.py:1103-1116`; account INR halt `live_safety.py:280-305, 436-445`; manual live buy pct check realized-only `service.py:398-400` (ST-06) | `test_risk_limits.py::test_daily_loss_halts_on_realized_plus_unrealized`, `::test_stale_mtm_snapshot_is_ignored`, `test_directional_exec.py::test_daily_loss_breaker_halts_entries` (pass) |
| 4b | Exits never blocked | **PASS** | `safety_supervisor.py:333-344` admits non-increasing effects before any switch | `test_risk_limits.py::test_mtm_breach_blocks_entries_never_exits` (pass) |
| 4c | `flatten_on_breach` default False, via `monitor._exit_position` | **PASS** | `live_safety.py:77`; `service.py:643-664` (+ watcher `:3225-3240`) | `test_risk_limits.py::test_flatten_on_breach_is_opt_in_and_round_trips`, `tests/services/test_daily_loss_watch.py` (pass) |
| 5 | `risk_pct` ≤ 2.0 at every surface | **PASS (backend) / UI drift** | API POST/PATCH use `EngineConfigModel` (`kite_engine.py:230-268`) → clamp `schemas.py:616-631`; DB load `state.py:46-52` validates; sizing re-clamps `shared_risk.py:150-166`; TMA has no risk_pct route; sim seeding uses same model. UI input `max={25}` (`TradeRulesPanels.tsx:391`) → ST-04. Live fill check uses raw `cfg.risk_pct` `service.py:1473` (still ≤2) → ST-05 | `test_risk_limits.py::test_risk_pct_capped_at_two_percent[*]`, `::test_risk_pct_rejects_non_numbers_clearly` (pass) |
| 6 | `record_trade()` on **every** SuperTrend close (paper/sim/live) | **FAIL** | journal-owned live/sim exits close at `execution_lifecycle.py:613-619` without `positions.close` → no `record_trade`; also skipped when exit price unknown (`calibration.py:180`, `monitor.py:1494`) → ST-01 | only `test_risk_limits.py::test_positions_close_records_trade_once_via_injected_service` (covers `positions.close` only) |
| 7 | Walk-forward has no lookahead | **PASS (Inferred)** | No SuperTrend walk-forward in app code. Snapback: IS selection on `slice_tapes(is)` only, OOS replay after choice, warm-up backwards only (`engines/snapback/walkforward.py:78-130, 575-625`) | `tests/engines/snapback/test_walkforward.py`, `tests/engines/intraday/test_walkforward.py`, `tests/engines/adaptive_edge/test_walk_forward.py` (pass) |
| 8 | Sensitivity sweep NOT implemented; flag docs implying it | **PASS code / FAIL docs** | `db.save_sensitivity` (`db.py:1304`) and `get_latest_sensitivity` (`:1317`) have no callers; **`docs/ai/rules.md:113-119` says the sweep "runs at startup and weekly … cached for 7 days"** → ST-07. No UI implies it. | — |
| 9 | Per-user breaker/tracker in `state.py`; CalibrationService only via `get_calibration_service` | **PASS** | `state.py:39-43`; sole provider `positions.py:511-523`; no direct `CalibrationService(` in app (tests only: `test_risk_limits.py:172`) | `test_risk_limits.py::test_calibration_singleton_persists_trades` (pass) |
| 10a | Live auto-entry needs `max_daily_loss_pct` + `stop_mode` broker/both | **PASS** | `service.py:1011-1034` (applies to sim too via `_live_like`) | `test_directional_exec.py::test_live_auto_entry_requires_broker_backed_stop_mode`, `::test_live_auto_entry_requires_daily_loss_cap` (pass) |
| 10b | Gamma live swing refused | **PASS** | `gamma_move_runner.py:544-565`, sim treated as live `:694` | `test_gamma_move_production.py::test_live_swing_entry_is_fail_closed_without_reference_broker_stop` (pass) |
| 10c | Entries refused outside market hours / stale data | **PASS** | `service.py:896-945`, checked twice `:1091`, `:1476` | `test_entry_expiry_window.py`, `test_directional_exec.py` mode tests (pass) |

---

## 4. Simulation parity (SIMULATION_MODE.md invariants 1–5)

| Inv. | Result | Evidence |
|---|---|---|
| 1 `SimulatedKiteClient` never reaches a real write | **PASS** | three disjoint sets `sim_client.py:60-82`; `__getattr__` refuses unknown names `:183-188`; writes go to `VirtualExchange` under the same capability guard `:191-221`; real client only via `resolve_real_client`, refusing simulated/foreign clients `quotes.py:178-200`; no engine code outside `services/simulation/` calls `real_client()` (rg: none). Tests `test_sim_client_boundary.py` (all pass). |
| 2 sim uid ↔ live account never cross | **PASS** | `accounts.py:160-180` (`_sim_violation`), `get` :561-563, `list_accounts` :566-569, `get_active` :687-700, postbacks exclude sim :703-720, `add` refuses sim uids :543; `_build_sim_client` asserts `_is_paper True` :1017-1029; auth refuses a login that *is* a sim uid `auth.py:300-305`. Tests `test_tenancy_accounts.py`, `test_tenancy_isolation.py`, `test_tenancy_view.py::test_the_broker_postback_can_never_resolve_a_sim_account` (pass). |
| 3 live-only machinery live-only; journal/idempotency/stop/daily-loss still apply to sim | **PASS with gaps** | sim runs `_live_like` lifecycle (`seam.py:34-36`); envelope/egress/binding skipped for `_is_paper True` (`execution_service.py:603, 784`); gaps ST-03, ST-09. |
| 4 user-visible "Simulation/virtual" | not in scope (UI agents) | — |
| 5 kill-switch/safe-mode/login/live daily-loss routes 403 in sim view | **PASS** | `auth.py:238-264` deny rules cover `/kite/trading/kill-switch`, `/kite/engine/emergency-halt`, `/ops`, `/operator` (`lanes.py:399` safe-mode), `/kite/accounts`, login/session/logout, `/kite/risk` (daily-loss PUT/DELETE `kite.py:1654-1677`), telegram; TMA refuses the header `telegram_webapp_auth.py:89-91`. Route-walk tests `test_tenancy_view.py::test_every_mutating_kite_route_is_scoped_by_the_view_or_refused_in_it` (pass). |

Doc drift: `SIMULATION_MODE.md:150` says the global kill switch "never appl[ies] to Simulation", but `assert_safe_to_trade` always checks the root scope (`live_safety.py:378-386, 414-421`) and the suite asserts the opposite (`test_tenancy_control.py:146 test_the_live_kill_switch_stops_sim_entries_but_not_sim_exits`). Code+test agree; the doc is wrong (ST-07). With today's root row HALTED (ST-08) no Simulation entry can occur either.

---

## 5. Trader soundness

- **Indicators/timeframe**: 21/1, 14/2, 7/3 on finalized 1H Heikin-Ashi (`HelpPane.tsx:51`), `drop_forming` + `developing_bar_signal` refusal → no repaint on the execution path. Good.
- **Strike/expiry**: nearest-money leg from ITM1/ATM/OTM1 (`schemas.py:436-437`), contracts inside T-`expiry_square_off_days` skipped (`service.py:1699-1715, 1249-1257`). Good.
- **Liquidity**: spread ≤5 %, OI ≥500 default (`schemas.py:376-377, 599-600`), quote unavailable ⇒ skip (`service.py:1360-1362`). Production preset lowers OI to 100 (`schemas.py:726`).
- **Stop vs ATR**: premium stop = delta-translated SuperTrend level, IV solved from the leg quote with 18 % fallback (`service.py:667-720`); entry refused when stop ≥ entry (`:1333-1338`).
- **Sizing**: risk-based, `allow_min_lot_over_risk` default False ⇒ refuses rather than over-risk (`:1265-1276`). Second fill-envelope check is looser than sizing when an allocation is set (ST-05).
- **Re-entry**: one auto position per underlying/contract (`:1074-1076`), scale-in blocked (`:1518-1520`), durable journal key per signal (`order_journal.py:135-143`).
- **Gaps/holidays**: `market_hours.entry_block_reason` + session-window check (`service.py:912-942`).
- **Evidence vs defaults (key concern)**: `docs/kite_st_permutation_backtest.md:18-29` — "0 of 60 configs are OOS net-positive" when buying options; delta-1 PF 1.05–1.15. Yet defaults are `vehicle="otm_options"`, `directional_mode=False` (`schemas.py:567-574`), and the "sweep-validated" Production Preset (`schemas.py:698-735`, button `TradingModeControls.tsx:354, 458-470`) keeps buying options. STRATEGIES.md:40-43 admits it; the UI says so only in the Help pane (`HelpPane.tsx:54`), not where ALGO is armed or the preset applied → ST-02.
- **Score column** 70–95 heuristic (`engine.py:137-165`) labelled "Engine conviction" — not calibrated to outcomes; hidden by default (`SignalBoard.tsx:759`) → ST-14.

---

## 6. Tests run (fixture-only, from worktree `backend/`)

Env each run: `STERLING_DB_PATH` and `STERLING_STATE_ROOT` under scratchpad, `KITE_*`/`TELEGRAM_*` unset; runtime `/home/nageshmadaram/.local/share/sterling/runtimes/py312-20261019-5dd83443/bin/python -m pytest -q -p no:cacheprovider`.

| Command (test paths) | Result |
|---|---|
| `tests/services/test_risk_limits.py tests/services/test_kite_engine_risk_persistence.py tests/services/test_risk_session_rules_20261101.py tests/services/test_daily_loss_per_account.py tests/services/test_daily_loss_watch.py tests/test_correlation.py tests/test_live_safety.py tests/engines/sterling_kite_engine/test_directional_exec.py tests/engines/sterling_kite_engine/test_entry_expiry_window.py tests/engines/sterling_kite_engine/test_state_service.py tests/engines/sterling_kite_engine/test_protection.py tests/engines/sterling_kite_engine/test_autoexec_gate_http.py tests/unit/test_execution_service.py tests/engines/snapback/test_walkforward.py tests/engines/intraday/test_walkforward.py tests/engines/adaptive_edge/test_walk_forward.py` | **477 passed**, 7 warnings, 85 s |
| `tests/unit/simulation tests/e2e_live/test_sim_e2e.py` | **553 passed, 2 failed**, 127 s |
| `tests/services/test_gamma_move_production.py tests/services/test_gamma_move_snapshot_audit.py` | **41 passed** |

Failures (reproduced alone, with and without the extra `STERLING_DB_PATH` export): `tests/unit/simulation/test_tenancy_alerts.py::test_sim_alerts_are_delivered_to_the_owners_targets_and_signals_are_not_repeated` and `::test_sim_alerts_use_the_legacy_bot_only_through_the_owner` — `telegram_kite._push_user` logs `OperationalError` from `route.effective_targets` (likely `no such table: telegram_user_alert_routes` in the fixture DB) and returns before delivering (`telegram_kite.py:3705-3713`) → ST-11.

---

## 7. Per-artifact cards (§5 template, condensed)

### [ST-C1] Supertrend engine service (`kite_engine/service.py` `_make_place_cb`)
Where: auto-scan loop → `service.py:958-1696`. Purpose: turn a fresh SuperTrend signal into one protected, risk-sized option/futures order. Who/when: ALGO-armed users, each hourly scan pass.
USER 3/5 — every refusal is logged with a plain reason (`state.log(..., "order_blocked", ...)`), but the activity log is the only "why no trade" surface. TRADER 3/5 — gates are thorough and ordered; defaults contradict evidence (ST-02). DEV 4/5 — 476-line closure is hard to test piecewise but heavily covered (`test_directional_exec.py` ~60 tests).
FINDINGS: ST-02, ST-05, ST-13. REDESIGN: extract `_cb` into a pure `EntryDecision` pipeline returning the first refusing gate (name + reason) and render that per row on the board ("Blocked by: daily loss ₹x ≥ ₹y"). Effort M, risk low (behaviour-preserving refactor with existing tests).

### [ST-C2] `kite_engine/state.py` (config, breaker, correlation, daily P&L)
Purpose: per-user durable risk state. USER n/a. TRADER 4/5 — breaker latches, fails closed on storage fault (`state.py:202-226`). DEV 4/5 — dense one-line functions (`state.py:108-136, 465-584`) hurt readability. Tenancy: dicts keyed by uid incl. `sim:` uids; sim storage fault never engages live SAFE_MODE (`:210-212`). FINDINGS: ST-03 (input, not state). REDESIGN: reformat one-liners; add `drawdown_status` source label to the UI badge. Effort S.

### [ST-C3] Positions registry (`kite_engine/positions.py`)
Purpose: SuperTrend open/closed book + close side-effects. DEV 3/5 — `close()` is the only place calibration is fed, yet the main live/sim close bypasses it. FINDINGS: ST-01, ST-10. REDESIGN: make `positions.close(exit_price=…)` the only way to set `CLOSED` (lint/test asserting no other `status = CLOSED` in `kite_engine/`). Effort S.

### [ST-C4] Monitor (`kite_engine/monitor.py`)
Purpose: tick-driven trail/stop exits, postback routing, reconciliation. TRADER 4/5 — exits never gated; unknown broker mode raises (`monitor.py:375-377`). DEV 3/5 — 1919 lines; postback handled first by `consume_order` (`:379-382`) so legacy close path at `:633-635` is reached only for non-journal orders (GTT children). FINDINGS: ST-01.

### [ST-C5] Live safety (`services/live_safety.py`)
Purpose: kill switch, durable control plane, INR daily loss, idempotency. TRADER 4/5 — realized+MTM, stale MTM ignored (`:189-197`). DEV 3/5 — minified style; duplicate legacy `daily_realized_pnl` (`:160`). FINDINGS: ST-08, ST-13, ST-07 (doc).

### [ST-C6] Execution service & order journal (`execution_service.py`, `kite_engine/order_journal.py`, `canonical_entry.py`)
Purpose: the one door for exposure increases. TRADER 5/5 — admission asked three times, durable key ignores config generation, empty order id ⇒ UNKNOWN. DEV 4/5 — risk approval is self-issued by the caller (ST-15); `avail_cap` fallback from `get_margins` (`:739-750`) unused by SuperTrend. FINDINGS: ST-15.

### [ST-C7] Simulation client (`simulation/sim_client.py`, `identity.py`, `accounts.py`, `auth.py` view)
Purpose: virtual tenant with zero path to real writes. DEV 5/5 — boundary pinned by tests against the real client's surface. TRADER 3/5 — equity/envelope differences make sim P&L non-comparable (ST-03, ST-09). FINDINGS: ST-03, ST-07, ST-09, ST-11.

### [ST-C8] Calibration service (`services/calibration.py`)
Purpose: adaptive win-rate from closed trades. DEV 2/5 — not per-tenant (sim + live pooled, ST-10), misses most live/sim closes (ST-01), no consumer found in the SuperTrend sizing path (calibration feeds nothing live today — Inferred from no non-test readers in `kite_engine/`). FINDINGS: ST-01, ST-10.

### [ST-C9] Walk-forward (`engines/snapback/walkforward.py`, `engines/intraday/walkforward.py`, `engines/adaptive_edge/walk_forward.py`)
Purpose: OOS validation. DEV 4/5 — explicit backward-only warm-up, purged folds, per-fold IS selection. No SuperTrend walk-forward exists in app code; SuperTrend evidence lives in `backend/study/` harnesses and docs. FINDINGS: none beyond ST-07 (rules.md sweep claim).

---

## 8. Findings

| ID | Sev | Lens | Title | Evidence | Verified/Inferred | Proposed fix | Effort |
|---|---|---|---|---|---|---|---|
| ST-01 | P1 | Dev | `record_trade()` skipped for journal-owned live/sim closes (invariant FAIL) | `execution_lifecycle.py:613-619` sets `CLOSED` directly; `monitor.py:379-382` routes live/sim postbacks there first; only `positions.close` calls `_record_calibration` (`positions.py:526-547`); exit price unknown also skips (`calibration.py:180`, `monitor.py:1494`) | Inferred (static; no calibration reference in `execution_lifecycle.py`) | Call `positions._record_calibration(p, entry_px, avg_exit)` in the close branch (or route through `positions.close`); test via `consume_order` | S |
| ST-02 | P1 | Trader | Defaults + "Production Preset" buy options although own study shows 0/60 OOS net-positive | `schemas.py:567-574, 698-735`; `TradingModeControls.tsx:458-470`; `docs/kite_st_permutation_backtest.md:18-29`; disclosure only `HelpPane.tsx:54` | Inferred | Show the evidence line in the ALGO-arm and preset modals; rename preset docstring/claims; consider defaulting vehicle to deep-ITM/futures | S |
| ST-03 | P1 | Trader/Dev | Simulation drawdown breaker ignores prior days' losses | sim `opening_balance` = static capital (`virtual_exchange.py:707`, `ledger.py:536`) → `account_equity_inr` `service.py:632-638` | Inferred | Report start-of-day cash (snapshot) as `opening_balance` in `VirtualExchange.margins` | S |
| ST-04 | P2 | User | Risk % input allows up to 25 %; backend silently clamps to 2 % | `TradeRulesPanels.tsx:391` vs `schemas.py:616-631` | Inferred | `max={2}`, `step={0.1}`, inline "max 2 %" | S |
| ST-05 | P2 | Trader | Live fill-envelope risk check uses raw `cfg.risk_pct` × full F&O capital, looser than sizing when an allocation / per-trade INR is set | `service.py:1473` vs `shared_risk.py:150-166` | Inferred | Reuse `(capital, effective_risk_pct)` from `sizing_inputs` | S |
| ST-06 | P2 | Trader | Manual live BUY daily-loss % check is realized-only | `service.py:398-400` vs auto `:1103-1116` | Inferred | Add `open_mtm_inr`/`refresh_open_mtm` as in `_cb` | S |
| ST-07 | P2 | Dev | Docs drift: sensitivity sweep "runs at startup and weekly"; `evaluate()` singletons; SIM doc says global kill switch never applies to sim; schema comment says daily loss is realized-only | `docs/ai/rules.md:113-130`; `docs/design/SIMULATION_MODE.md:150` vs `test_tenancy_control.py:146`; `schemas.py:601-604` | Verified (read) | Rewrite those sections to match code | S |
| ST-08 | P2 | Trader/Ops | Root control-plane row HALTED (`kill_switch`) ⇒ every entry, live and Simulation, refused today | `evidence/state-snapshot-start.json` (`global/default/default` HALTED); `live_safety.py:378-421` | Verified (snapshot) | Surface "Global kill switch ON" (not "legacy uid") on Sim + Live headers | S |
| ST-09 | P2 | Trader | Sim skips day-one envelope & live lot ceiling and trades without breaker when equity unreadable ⇒ sim sizes/P&L not comparable to live | `service.py:1054-1059, 1388-1395`; `execution_service.py:784` | Inferred | Apply envelope/lot ceiling to `is_simulated` clients too (virtual money) | M |
| ST-10 | P2 | Dev | Calibration pool is global: all tenants and Simulation mixed | `positions.py:526-534`, `calibration.py:170-185` (no uid) | Inferred | Key trades by uid/mode or skip sim | S |
| ST-11 | P2 | Dev | 2 failing sim alert tests | `tests/unit/simulation/test_tenancy_alerts.py:161,177` (`OperationalError` in `effective_targets`) | Verified (ran) | Create `telegram_user_alert_routes` in the test fixture / init path | S |
| ST-12 | P2 | User | "Apply Production Preset" replaces the whole config but the modal lists 6 fields | `kite_engine.py:276-280`; `TradingModeControls.tsx:462-469` | Inferred | Merge preset over current config or list every changed field | S |
| ST-13 | P3 | Dev | `_cb` pre-check `assert_safe_to_trade` omits uid ⇒ checks root scope only (canonical re-checks per user) | `service.py:1421-1422` | Inferred | Pass `uid`/`account_id` | S |
| ST-14 | P3 | Trader | "Score" 70–95 heuristic presented as conviction | `engine.py:137-165`; `SignalBoard.tsx:138` | Inferred | Rename "Setup quality (heuristic)" or remove | S |
| ST-15 | P3 | Dev | Canonical "risk approval" is self-issued by the engine (`approved=True`) | `canonical_entry.py:114-129` | Inferred | Document as attestation; keep independent shared-risk/envelope gates | S |

No P0 found: no path lets a sim uid reach a real client, no SuperTrend auto-entry bypasses breaker/daily-loss/stop requirements, exits are never gated.
