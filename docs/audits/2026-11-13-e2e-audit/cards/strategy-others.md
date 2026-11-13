# Strategy deep-dive (non-SuperTrend) — Snapback (+ scalp), Gamma Unwind, EMA Trend

Auditor: SG · 2026-11-13 (market hours, read-only) · Worktree `claude/e2e-audit-47ddc6`.
Method: code reading (file:line), fixture-only pytest/vitest, repo evidence docs. No UI sign-in, no non-GET requests, no DB access.

**Scope note.** Mid-audit the lead narrowed scope to Snapback (+ scalp), Gamma Unwind and EMA Trend. Price Rules (`app/services/price_rules.py`, `strategy_id="price_rules"`) is a **distinct** engine from EMA Trend (`app/services/ema_trend/`, `strategy_id="ema_trend"`) and is therefore not covered. Archived strategies, read-only scans and Navigator were dropped; one short appendix (§A) keeps the two facts already established before the scope change.

Verified = I ran it / observed it. Inferred = from reading code.

---

## 0. Test runs (Verified)

Environment for every run: cwd `backend/`, `STERLING_DB_PATH` + `STERLING_STATE_ROOT` pointed at a fresh scratchpad dir, `KITE_*`/`TELEGRAM_*` unset, runtime `py312-20261019-5dd83443`. No suite contacts a broker (fixture/fake clients; checked for `KiteConnect(`/`requests.get`/`httpx` in the selected files — none).

| Suite | Command | Result |
|---|---|---|
| Backend: every test file whose name matches `snapback`, `gamma`, `ema_trend` + `tests/engines/ema_trend/` (194 files) | `python -m pytest -q -p no:cacheprovider $(cat files.txt)` | **3817 passed, 1 failed** in 304.5 s (exit 1) |
| Backend: cross-cutting gates used by these strategies | `python -m pytest -q -p no:cacheprovider tests/services/test_execution_safety_20261101.py tests/unit/test_trade_journal_hooks.py tests/unit/test_mode_execution.py` | **60 passed** in 6.88 s |
| Frontend: 20 Snapback/Gamma/EMA component + hook test files | `npx vitest run <20 files matching Snapback|Gamma|EmaTrend|snapback|gammaMove|emaTrend|useSnapback|useEmaTrend|useExecuteSnapback>` | **20 files, 220 tests passed** (11.1 s) |

**The one failure (Verified, deterministic — reproduced alone in 1.7 s):** `tests/unit/test_snapback_fault_injection.py::test_an_alert_transport_outage_does_not_fail_the_evidence_cycle` asserts `backup_ok is True`, but its fake `_Artifact` (`:146-148`) has no `directory`, and since #565 ("fail closed for incomplete scheduled recovery", commit `794d4844b`) `SnapbackOpsScheduler` augments the backup from `artifact.directory` and sets `backup_ok=False` on any exception (`app/services/snapback_ops_scheduler.py:346-364`). Code behaviour is the intended fail-closed one; the test fixture is stale. Not a trading-path defect, but the suite is red (SG-18, P3). Fix: give the fake `_Artifact` a `directory` and inject `augment_backup_fn` returning no gaps.

---

## 1. Snapback (`strategy_id="snapback"`) — swing lane + scalp lane

### 1.1 Plain-English spec
- **Swing (daily):** when a stock closes through its own 20-session high while stretched ≥1.5 ATR above its 20-session mean, and the index is weak, buy a ~40–60 DTE put at ~0.70 delta and short an index future to hedge the market out. The edge is *relative* (≈ +1.5 pp vs a day-matched put), not directional (`docs/strategy/snapback/README.md:9-17`).
- Size: fixed lots (capped by `max_lots`) or a premium budget % of the configured capital. Stop: a fixed premium-% stop held at the broker (GTT). Exit: time stop after `hold_days` sessions, target, runner logic, hedge closed with it.
- **Scalp / intraday / ultra / overnight lane:** on a *closed* 1–60 min bar, a 2-SD Bollinger-style break that reverses back inside the band → buy the option; target/stop/trail in premium points; square off by the configured minute.
- **Refuses:** engine off, AUTO off, no walk-forward promotion (AUTO only), `STERLING_LIVE_EXECUTION` off, lane not live-capable, safe mode / recovery / unresolved intents / daily-loss halt / foreign exposure / family stop, unhealthy or unreconciled book, outside session or within 5 min of close, monitor-only stop, spreads, non-horizon swing exits.

### 1.2 Code trace
`SnapbackDispatcher.cycle` (`services/snapback_dispatcher.py:323`) → reconcile + exits first (`:380-390`) → `origination_blockers` (`:146-198`, journaled via `_journal.sb_blocked` `:410-412`) → plan producer (`snapback_plan_producer.py`, `unsupported_config_reasons` `:410-428`, lane sizing `_swing_levels :432` / `_scalp_levels :474`, capacity `:565-580`) → `SnapbackLiveExecutor` → `snapback_live_wiring.py:1183-1213` builds `ExecutionRequest`/`RiskApproval` with `available_entry_capital` → `CanonicalExecutionService.submit_order` (release scope `execution_service.py:520-534`, request-bound risk proof `:537-560`, pre-send re-checks `:995-1030` incl. `release_entry_authority.entry_refusal`, `shared_risk.entry_refusal`, `may_originate` again, `is_trading_allowed`) → broker/sim client → `reconcile_book` → `SnapbackExitManager.tick` (`snapback_live_exits.py`) → positions registry. Manual arm uses the same producer + executor (module docstring `:26-27`).
- Shares the canonical execution path: **yes** (Inferred).
- Kill switch / SAFE_MODE / daily-loss halt / recovery: via `SafetySupervisor.snapshot` (`snapback_readiness.py:205-220` → `safety_supervisor.py:186-290`). STERLING_LIVE_EXECUTION: `origination_blockers :163-164`. Market hours: `entry_block_reason(..., buffer_minutes=5)` `:183-191`. Stale data: `RESCAN_AGE_S=300` rescan, `row_stale` reason. Broker-held stop: `broker_stop_required` `snapback_plan_producer.py:424-427`; a fill without protection → `PROTECTION_FAILED` → `engage_kill_switch` (`snapback_dispatcher.py:776-778`). Drawdown breaker (SuperTrend's `DrawdownCircuitBreaker`): **not used** by Snapback (it is SuperTrend-only by design; Inferred).
- **Live auto-entry requirement check (lead's question):** broker stop — **PASS** (`broker_stop_required`). Daily loss — **PARTIAL**: the *account* breaker (`live_safety.daily_loss_state`, realized+MTM, default enabled ₹-1,500 hard halt, `live_safety.py:68-84,280-305`) applies through SafetySupervisor, but Snapback's **own** `scalp_daily_loss_pct` is never read on the live path (see SG-01). Unlike SuperTrend (`kite_engine/service.py:1028-1033`), no rule refuses live AUTO when no daily-loss limit is configured; the account default being enabled is what protects it.
- Live AUTO additionally needs a walk-forward promotion (`_evidence_allows_auto :119-143`) unless `STERLING_SNAPBACK_EVIDENCE_WAIVED=1`; independently, live entries need release gate G7 (`release_entry_authority.py:19,153-157`), which is not verified per `docs/operations/CERTIFICATION_AND_ECONOMIC_STATUS_20261027.md:16-18`. So today Snapback cannot originate real money by AUTO or manual click (Inferred).

### 1.3 Logic soundness (trader)
- **Finalized bars:** swing uses `_drop_forming` → `closed_daily_candles` (`snapback.py:342-345`); scalp uses `t + tf*60 <= now` and refuses a stale last bar (`engines/snapback/intraday.py:112-119`). Good — no repaint.
- **Strike/expiry:** delta-targeted with its own skewed BS model (README:71-79). Default `min_dte=40`/`max_dte=60` is shared with the **scalp** settings form (`SnapbackScalpSettings.tsx:41-42`) — a 1-minute scalp in a 40–60 DTE option is a slow, low-gamma vehicle; scalp default expiry choice is not justified anywhere I could find (P2, Inferred).
- **Sizing:** scalp risk budget = `cfg.capital_inr × scalp_risk_pct` (`intraday.py:218-228`) where `capital_inr` is a **typed number** ("Money in the account", `SnapbackScalpSettings.tsx:24`), not broker equity; `scalp_risk_pct` accepts up to **5%** (`engines/snapback/config.py:698`) vs Sterling's 2% `MAX_RISK_PCT` (`sterling_kite_engine/schemas.py:374`). Bounded in practice by `max_lots`, the day-one envelope and fresh-capital check (SG-02).
- **Day/trade caps & cooldown:** enforced in the backtest loop only (`intraday.py:412-421`); no live consumer of `scalp_max_trades_per_day`, `scalp_cooldown_bars`, `scalp_daily_loss_pct` (`rg` over `services/` returns only `snapback_replay*.py`) — SG-01.
- **Filters:** PCR/OI/VWAP "ablation" toggles have **no implementation** anywhere (only declared in `engines/snapback/config.py:129-131`) — SG-03. "Maximum entry ADX" only takes effect if the separate ADX toggle is on **or** the value is < 25 (`intraday.py:137`) — raising it to 40 silently does nothing (SG-04).
- **Costs:** scalp uses user-entered round-trip points + fixed ₹ (`snapback_plan_producer.py:486-488`); swing uses `snapback_costs*.py`. No STT/GST/stamp breakdown verified at broker (charges are modelled).
- **Stops:** fixed premium %, no trail on swing by design (README; replay test `test_a_position_that_does_not_trail_keeps_its_stop`). Hedge: one NIFTY future; opposing hedges refused (`snapback_plan_producer.py:518 opposing_hedge`); a pending hedge blocks new entries (`hedge_incomplete :90-115`). Sensible.
- **Correlation across strategies:** only the shared account envelope / shared_risk; no cross-strategy correlation tracker (SuperTrend's tracker is per-strategy). Snapback's short-future hedge can net against other strategies' NIFTY exposure at Kite (by symbol+product) — the code only checks Snapback's own book (`opposing_hedge`). Inferred P2.
- **Gap/expiry/holiday:** session check uses the exchange calendar; expiry buffer `RUNNER_EXPIRY_BUFFER_CALENDAR_DAYS`; gaps through the GTT stop can exceed planned risk (stated in UI hint).

### 1.4 Evidence
- 23-Oct OOS: 198 **modelled** swing trades, +₹7.33 L simulated net incl. modelled hedge, −13.05% DD; parameter-selected variant 127 trades with CI crossing zero; 633 sessions, not 9 years (`docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md:21-34`). Fails PROMOTION_POLICY (≥300 authoritative trades, ≥60 sessions, DD ≤10%).
- Scalp/ultra: "positive aggregate from a narrow subset; 3 contract-processing exceptions per mode" (`CERTIFICATION_AND_ECONOMIC_STATUS_20261027.md:16`). Option prices are **modelled** (RV×VRP), no option price history (README:96-104). Not net-of-real-costs, not survivorship-checked for the F&O list history.
- UI: scalp form says "Daily swing results do not validate other trading modes" (`SnapbackScalpSettings.tsx:72-77`) and readiness exposes `evidence_advisory`. Reasonably honest.

### 1.5 Explainability
Good: every refusal is a short code with plain text (`snapback_readiness.py:316-345`), surfaced by `/config/snapback/live-readiness` (`config.py:860-911`) and the board's disabled-hint (`SnapbackBoard.tsx:184-188,334,365,379`); blocked AUTO cycles are journaled (`sb_blocked`). Gap: `supported_scope.max_daily_loss_pct` reports `scalp_daily_loss_pct` as if it were a live limit (`config.py:909`) — SG-01.

### 1.6 Simulation parity
Same dispatcher/producer/executor; sim uid exempt only from the walk-forward evidence gate (`:133-135`). **But** `origination_blockers` adds `kill_switch` whenever `STERLING_LIVE_EXECUTION` is off, without an `is_sim_uid` exception (`:163-164`) — with prod's `live_execution:false` (P0-preflight) Simulation AUTO for Snapback would be blocked with "kill switch", unlike Gamma/EMA (SG-05, Inferred — needs a fixture test to confirm). Execution parity of the virtual client itself belongs to the Simulation auditor.

### [SG-C1] Snapback settings + Scalp settings + Snapback screen (§5 card)
Where: Connect → Snapback; `frontend/src/components/SnapbackSettings.tsx` (688 lines), `SnapbackScalpSettings.tsx`, board `components/kite/board/SnapbackBoard.tsx`, hook `hooks/useSnapback.ts`; API `/config/snapback*`, `/snapback/live`, `snapback_plans.py`.
Purpose: configure and operate the hedged put-fade (swing) and the intraday scalp lane.
Who/when: an experienced options trader, pre-market (swing plans) and intraday (scalp).

USER LENS — 5-sec clarity **2/5** (≈45 numeric fields across swing + scalp; "Assumed vol premium", "Put skew", "Skew above spot", "Sold leg delta", "Realised-vol window", "Ablation indicator experiments"); jargon list: VRP, skew, delta, stretch, ablation, runner, ADX, RV percentile → propose plain wording ("How far above its average", "Option sensitivity (delta)", "Test filters (not for live)"). Next action **3/5**: saving does not trade (stated). Safe vs dangerous **2/5**: live-incompatible values (sold-leg delta >0, premium trail >0, regime-flip exit >0) are ordinary inputs whose hint says "(tested)" but not "blocks live trading" (`SnapbackSettings.tsx:598-645`). States: readiness gives blocker text; stale rows marked "restored_from_last_scan". Mobile/theme: covered by 2026-10-29 screenshots (`docs/evidence/2026-10-29/stream-health-release/visual/settings-snapback-*`), not re-verified today.
TRADER LENS — correctness **3/5** (limits shown that live ignores: SG-01/03/04); freshness **4/5**; decision support **4/5** (why-blocked codes); speed **3/5**; edge cases **3/5**.
DEVELOPER LENS — code↔UI match **2/5** (SG-01, SG-03, SG-04); data path OK (react-query hooks; revisioned saves); tests: 220 vitest incl. `SnapbackSettings.test.tsx`, `SnapbackBoard.test.tsx` pass — none asserts that scalp risk/day limits are live-enforced; tenancy: `_snapback_uid(user)` server-side.

FINDINGS
| # | Sev | Lens | Evidence | V/I |
|---|---|---|---|---|
| SG-01 | P1 | Trader/Dev | Scalp "Daily loss limit", "Daily trade limit", "Entry cooldown" (`SnapbackScalpSettings.tsx:29-31`) are only applied in the backtest loop (`engines/snapback/intraday.py:412-421`); no consumer in `services/snapback_dispatcher.py`, `snapback_plan_producer.py`, `snapback_live_*`; readiness reports `max_daily_loss_pct: cfg.scalp_daily_loss_pct` (`api/v1/endpoints/config.py:909`). Live relies only on the account-wide breaker. | Inferred (rg-verified absence) |
| SG-02 | P1 | Trader | `scalp_risk_pct` accepts 0.01–5% (`engines/snapback/config.py:698`, UI max 5 `SnapbackScalpSettings.tsx:25`) against the 2% product cap; sized off typed `capital_inr`, not broker equity (`intraday.py:218-219`). | Inferred |
| SG-03 | P2 | User/Dev | PCR / OI-change / VWAP filter switches (`SnapbackScalpSettings.tsx:115-126`) have no implementation (`use_pcr_filter|use_oi_filter|use_vwap_filter` appear only in `engines/snapback/config.py:129-131`). | Inferred (rg) |
| SG-04 | P2 | Trader | "Maximum entry ADX" ignored when ≥25 unless the ADX toggle is on (`intraday.py:137`). | Inferred |
| SG-05 | P2 | Dev | Simulation Snapback AUTO blocked by `kill_switch` when `STERLING_LIVE_EXECUTION` is off — no sim exception (`snapback_dispatcher.py:163-164`), unlike the evidence gate (`:133-135`). | Inferred |
| SG-06 | P2 | User | Live-incompatible settings (`short_leg_delta`, `premium_trail_pct`, `exit_on_regime_flip`, `stop_mode=monitor`) look like normal knobs; consequence only appears later as a readiness blocker (`snapback_plan_producer.py:410-428`). | Inferred |
| SG-07 | P2 | Trader | Scalp form inherits swing expiry defaults 40–60 DTE (`SnapbackScalpSettings.tsx:41-42`). | Inferred |
| SG-08 | P3 | Docs | STRATEGIES.md:9 describes Snapback only as daily/after-close; scalp/intraday lanes and their weaker evidence are not mentioned. | Verified (read) |

REDESIGN PROPOSAL
- Problem: too many knobs, some decorative or backtest-only, mixed with live-binding ones. Change: split each lane's form into **"Live limits (enforced at order time)"** vs **"Backtest / research only"** with a lock icon; hide the ablation section behind "Research"; render live-incompatible values with an inline red "Blocks live entries: …" chip; show the **effective** live risk per trade = min(risk%, 2%) × broker equity. Enforce `scalp_daily_loss_pct`, trade cap and cooldown in `origination_blockers`, or remove them from the live form. Benefit: what you set is what trades. Effort M (UI) + M (backend). Risk: low; tighter gates only.
```
[Snapback · Scalp]  Live: BLOCKED (G7 evidence, live execution off)   [why ▾]
 Live limits (enforced)             | Research only (backtest)
  Risk/trade 0.5% (max 2%) ₹—        |  PCR/OI/VWAP filters (not live)
  Daily loss 2% · Trades/day 6        |  Vol premium, skew, RV window
  Stop at Zerodha ✔ both              |
```

---

## 2. Gamma Unwind (`strategy_id="gamma_move"`)

### 2.1 Plain-English spec
Watches the highest-OI out-of-the-money option per stock near daily supply/demand zones. On closed 5-min bars it looks for open interest falling from its session peak while volume builds in a tight base (hidden "E2"); the live tick that breaks the base fires "E1". Four gates (zone, liquidity, direction, unwind) grade it: 4/4 = ENTRY, 3/4 = strong watch, else watch. Only ENTRY can trade, at a fixed `execution_lots` (default 1). Targets +20% (T1, stop moves to entry) and +40% (T2). Contracts with ≤1 DTE are intraday (premium stop at base-low, flat by 15:20); longer ones are "swing" with an underlying daily-close stop — **live swing is refused**. Refuses stale (>180 s) signals and intraday entries after the cutoff (`docs/strategy/gamma-move/README.md`).

### 2.2 Code trace
Tick → `_register_signals` (`gamma_move_runner.py:449-473`; AUTO calls `arm` per fresh ENTRY, refusals noted + Telegram "ENTRY NOT TAKEN" + `_journal.gm_skip`) → `arm` (`:595`): enabled, legacy/unreconciled-P&L holds (`:596-640`), tier, `stale_signal_gate` (`:526-540`, 180 s), duplicate holding, lot size, `freeze_refusal`, `hold_gate` with sim treated as live (`:694`), `_safety` = `live_safety.assert_safe_to_trade(check_daily_loss=True)` (`:264-273`, `:699`) → `canonical_strategy_entry.submit_entry` (self-issued `RiskApproval`, fresh F&O capital, `canonical_strategy_entry.py:54-142`) → `CanonicalExecutionService.submit_order` → `resolve_entry_fill` → `_ensure_protection` (GTT) and halt-new-entries if a live position is unprotected (`:795-800`) → exits via `ReduceBound`-bound market sell (`:1893-1915`).
- Swing refusal: **PASS** — `hold_gate` returns `reference_swing_protection_unavailable` when `paper is False` (`:555-559`); sim is judged as live (`:693-694`); adoption of a live swing is also blocked (`:3364-3370`). Tests: `tests/services/test_gamma_move_production.py`, `test_gamma_move_live_audit.py` reference the code (in the backend run above).
- Broker stop for live intraday: **PASS** — `stop_mode=="monitor"` refused (`:560-564`).
- Daily loss: account breaker via `_safety` + canonical; no Gamma-specific limit. Drawdown breaker: not used (SuperTrend-only).
- STERLING_LIVE_EXECUTION: `hold_gate(live_enabled=...)` — but `arm()` never passes `live_enabled`, so it defaults True (`:546,694`); the flag is enforced downstream by canonical execution/live posture (Inferred) and by the board's `entry_gate` display. P3 consistency note.
- Market hours: **no explicit session/holiday check in `arm`** — relies on E1 being tick-driven + 180 s freshness + cutoff; the canonical service has no market-hours gate either (rg: no session/market-hours check in `execution_service.py`, `live_safety.py`, `safety_supervisor.py`). STRATEGIES.md:19-21 claims entries "are refused outside market hours" as a canonical property (SG-10).

### 2.3 Logic soundness
- Closed 5-min bars for E2, live tick for E1 (intentional, parity with reference client). E1 on a tick can fire on a single print in an illiquid OTM option; the liquidity gate uses closed-bar average lots, not live spread. No bid/ask spread check before the limit buy at `sig.entry` (Inferred, P2 SG-11).
- Sizing: fixed lots, **not** risk-based; risk per trade = (entry − base-low) × lots × lot size, unknown in advance to the user; no `risk_pct` link (SG-12, P2).
- Product always NRML (so GTT works) even for intraday; day-end exit 15:20 by the runner — if the process is down at 15:20, an NRML position carries overnight with its GTT (Inferred).
- HOI-1 strike selection, expiry list switch at ≤7 trading days — faithful to reference; no own evidence.

### 2.4 Evidence
`gamma_modes_backtest_2026-10-21.json`: 15 sessions incomplete, one underlying signal; "a positive one-trade mode is not statistical evidence" (`CERTIFICATION_AND_ECONOMIC_STATUS_20261027.md:15`). The reference client is alert-only (README). **There is no OOS or net-of-cost evidence for Gamma execution.** G7 economic gate required and unverified → live entries blocked by release authority.

### 2.5 Explainability
Good: `entry_gate` single source of truth for board + alerts (`:569-589`), board shows the reason on a disabled Buy (`GammaMoveBoard.tsx:442-443,704-751`), every skip journaled (`gm_skip`), AUTO refusals alerted once per signal.

### 2.6 Simulation parity
Same `arm` path; sim judged by live rules (`is_live_like`), sim halts only the virtual tenant's kill switch (`:221-230`). PASS (Inferred).

### [SG-C2] Gamma Unwind settings panel (§5 card)
Where: Connect → Gamma Unwind; `components/GammaMoveSettings.tsx` (313 lines), `kite/GammaMoveSettingsPanel.tsx`, board `kite/board/GammaMoveBoard.tsx`, hook `useGammaMove.ts`.
USER **2/5**: reference-spec jargon exposed verbatim — "E1/E2", "D68", "HOI-1", "`strategy.yaml top_n_oi`", "C primary range limit", "H minimum base range", "8% with 1% tolerance means A passes at 7%" (`GammaMoveSettings.tsx:154,177,198,204`). Execution controls (Algo execute, lots, stop transport) are well placed at the top. TRADER **3/5**: no display of rupee risk per trade for the fixed lot size; swing-refused rule explained on the board. DEV **4/5**: fixed invariants rendered disabled (`:219-220`); `GammaMoveSettings.test.tsx`, `GammaMoveBoard.test.tsx`, `gammaMove.test.ts` pass.

FINDINGS
| # | Sev | Lens | Evidence | V/I |
|---|---|---|---|---|
| SG-09 | P2 | User | Reference-spec letters/IDs in labels/hints (`GammaMoveSettings.tsx:154-207`) | Verified (read) |
| SG-10 | P2 | Docs/Trader | No session/holiday check in `arm` (`gamma_move_runner.py:595-704`) nor canonical layer; STRATEGIES.md:19-21 claims a canonical market-hours refusal | Inferred |
| SG-11 | P2 | Trader | No live bid/ask spread or quote-age check before the E1 limit buy (`arm` uses `sig.entry` only, `:703`) | Inferred |
| SG-12 | P2 | Trader | Fixed `execution_lots` sizing; per-trade ₹ risk never shown or capped by `risk_pct` (`:682`) | Inferred |
| SG-13 | P3 | Dev | `arm` calls `hold_gate` without `live_enabled` (`:694` vs `:546`); live-flag message only shown on the board | Inferred |

REDESIGN PROPOSAL: three tiers — "Execution (what trades)" [Algo execute, lots + **₹ risk at current base**, stop at Zerodha], "Signal rules (reference 0.8.2, rarely changed)" collapsed, "Fixed by reference" read-only list. Replace letters with words (A → "OI drop", C/H → "tight base"), keep the code in a tooltip. Effort S. Risk: none (labels only).

---

## 3. EMA Trend (`strategy_id="ema_trend"`) — "Directional" daily/weekly

### 3.1 Plain-English spec
Buy-only. On the daily chart, wait for EMA-10 to cross above EMA-21, then enter on a retest of EMA-10/21 with a bullish confirming candle, or on a breakout from a tight 3–5 bar box; weekly SuperTrend is context. Stop below the last confirmed swing low (−0.1 ATR). Sell a quarter at 4R, trim on second closes below each EMA, close the rest on a lower high after a bearish cross; add only on fresh strength, never average down. Size by a risk fraction (≤0.5%) of a **paper allocation**, ≥4 shares/lots, with a cost-budget check. **Practice money only — it cannot send a real order.**

### 3.2 Code trace & sim-only enforcement (PASS, 3 independent layers)
`runner.run_user` (`services/ema_trend/runner.py:178-230`): manage campaigns → scan every 5 min → AUTO only if strategy AUTO + sim-tenant master AUTO + not paused (`:210-211`) → `execution.build_plan` (`execution.py:136+`: config revision CAS, `_session_check` calendar + entry window `:128-133`, expiry-day block, `_risk_blockers` daily-loss + drawdown latches with **stale-mark refusal** `:70-118`) → `arm` → `submit_action` (`:277`, request `:351-363`) → `CanonicalExecutionService.submit_order`.
1. `require_virtual`: only a concrete `SimulatedKiteClient` with the sim account id (`execution.py:54-56`).
2. `execution_mode: Literal["PAPER"]` in config and API (`engines/ema_trend/config.py:79`, `api/v1/endpoints/ema_trend.py:47`).
3. `release_scope.may_originate("ema_trend", uid)` → true only for a sim uid (`core/release_scope.py:29-33`), re-checked before send (`execution_service.py:1012-1015`).
Stops are a paper monitor, not broker protection (`runner.py:147-151`, event `coverage: PAPER_MONITOR_ONLY`). Kill switch / SAFE_MODE / daily-loss via canonical `is_trading_allowed` for the sim tenant (Inferred).

### 3.3 Logic soundness
- No look-ahead found: pivots attach at `confirmed_index` (`engines/ema_trend/features.py:101-117`, `pivots.py:19-20`); weekly context selected by `available_ms` (`features.py:98-108`); box stop uses pivots with `confirmed_index < i` (`setups.py:84`); gaps reset setups (`setups.py:28-32`); tapes keep only completed bars (`scanner.py:128-131`). Retest-path pivot list is built from already-confirmed pivots only, so also causal.
- Sizing is careful (decimal, full rebuild-and-liquidate cost reserve, 15% cost cap, `sizing.py:19-46`); drawdown/daily-loss latch on mark-to-market with unknown/stale marks treated as refusals.
- Paper fees are bps estimates (`fee_schedule` disclosed in UI).
- Evidence: overnight −₹15,431 over 25 trades; intraday −₹1,545/1 trade; other modes 0 trades (`CERTIFICATION_AND_ECONOMIC_STATUS_20261027.md:14`); VALIDATION_REPORT is functional, not economic (`docs/strategy/ema-trend/VALIDATION_REPORT.md:41-45`). UI says "Evidence remains inconclusive" (`EmaTrendSettings.tsx:88`) — it is actually **negative** on the only measured sample (SG-15).

### 3.4 Explainability / parity
Setup reasons are explicit codes (`WAITING_FOR_RETEST_OR_BOX`, `ST_CONTEXT_BLOCKED`, `STOP_DISTANCE_OUT_OF_BOUNDS`, … `setups.py:48-101`); AUTO decisions stored with blockers (`runner.py:222`); management errors journaled (`MANAGEMENT_BLOCKED`). Sim parity is trivially true — sim is the only path.

### [SG-C3] EMA Trend settings (§5 card)
Where: Connect → Signal engines → "EMA Trend" (`ConnectPane.tsx:1151,1426`) → `components/EmaTrendSettings.tsx`.
USER **3/5**: clear "Paper only / No real orders" header; but risk limits are decimal fractions ("0.0025 = 0.25%", `:138`) and the panel contains a **"Check Kite live readiness"** button plus "Live trading blocked · N certification checks" (`:90-110`) for a strategy that has no live path — invites the question "how do I unblock it?". TRADER **3/5**: allocation in ₹ is clear; daily-loss/drawdown fractions are of the *paper* allocation (stated). DEV **4/5**: revision CAS + conflict banner, draft guard, 162+ backend and focused vitest suites (`EmaTrendSettings.test.tsx`, `useEmaTrend.test.tsx`, `EmaTrendReadiness.test.tsx` pass).

FINDINGS
| # | Sev | Lens | Evidence | V/I |
|---|---|---|---|---|
| SG-14 | P2 | User | Live-readiness button and "certification checks" shown on a paper-only engine (`EmaTrendSettings.tsx:89-110`); live scaffolding (`services/ema_trend/live_*.py`) exists but cannot originate (`release_scope.py:29-33`) | Verified (read) |
| SG-15 | P2 | Trader | "Evidence remains inconclusive" vs measured negative backtest (`CERTIFICATION_AND_ECONOMIC_STATUS_20261027.md:14`) | Verified (read) |
| SG-16 | P3 | User | Risk inputs as decimal fractions (`EmaTrendSettings.tsx:15-25,138`) | Verified (read) |

REDESIGN PROPOSAL: show risk inputs as % with ₹ equivalents of the paper allocation; replace the live-readiness block with a single line "Live trading is not available for EMA Trend in this release" (keep diagnostics under an Operations link); add a one-line evidence badge "Backtest: −₹15.4k / 25 trades (Oct 2026)". Effort S.

---

## 4. Invariant checklist rows relevant to these three

| Invariant | Snapback | Gamma | EMA Trend |
|---|---|---|---|
| No hidden alternative entry path (all entries via `CanonicalExecutionService.submit_order`) | PASS (Inferred: `snapback_live_wiring.py:1183-1213`, `snapback_live_executor.py:1308-1326`) | PASS (`gamma_move_runner.py:704-720`; direct `client.place_order` only for `ReduceBound` exits `:1893-1915`) | PASS (`execution.py:351-363`) |
| Live auto needs daily loss + broker stop | Broker stop PASS; strategy daily-loss **FAIL** (SG-01), account breaker applies | Broker stop PASS; account breaker only | N/A (no live) |
| Gamma live swing refused | — | **PASS** (`:555-559`, `:3364-3370`) | — |
| Entries refused outside market hours | PASS (`snapback_dispatcher.py:183-191`) | **UNVERIFIED/weak** (SG-10) | PASS (`execution.py:128-133`) |
| Stale-data refusal | PASS (rescan >300 s, `row_stale`) | PASS (180 s signal age) | PASS (quote age, stale marks) |
| `risk_pct` ≤ 2% | **FAIL** for `scalp_risk_pct` (≤5%, SG-02) | N/A (fixed lots) | PASS (≤0.5% fraction) |
| Sim vs live separation | PASS, but sim AUTO blocked by live flag (SG-05) | PASS | PASS (3 layers) |
| Drawdown breaker / correlation / `record_trade` | SuperTrend-only invariants; not applied here (by design) | same | own allocation drawdown latch |

## Appendix A — facts recorded before the scope change (not expanded)
- Archived engines (Adaptive Edge, Intraday, Opening Volume) **cannot originate real-money entries** server-side: `release_scope.may_originate` returns False for any non-sim uid (`core/release_scope.py:35-41`), enforced at `execution_service.py:520-534` and re-checked before send (`:1012-1015`). Opt-in only restores *simulation* origination. STRATEGIES.md:28-30 ("Enabling them permits entries through the same execution controls") overstates this (SG-17, P3 docs).
- Their direct `client.place_order` call sites are exits wrapped in `ReduceBound.closing` (`intraday_runner.py:1053,1134`, `adaptive_edge_runner.py:1463`, `opening_volume_execution.py:195`).
