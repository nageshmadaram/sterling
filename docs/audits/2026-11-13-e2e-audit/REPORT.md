# Sterling strategy audit — 13 November 2026

**Scope (user's revision, 12:15 IST):** "audit strategies only - supertrend, gamma, ema, snapback; skip rest". This covers:
- the §6 deep-dive for Supertrend, Gamma Unwind, EMA Trend and Snapback (with scalp)
- the CLAUDE.md §C invariants that apply to these four
- a §5 card and a redesign for each strategy's own screens
- Simulation parity, the evidence review, and the signal → explanation → why-blocked path
- the strategy tests

Out of scope: the full app inventory, non-strategy panes, general user journeys, Price Rules, archived strategies, read-only scans, media, admin, mobile and the repo-wide developer audit.

**Mode:** read-only audit during market hours (Friday 12:00–12:25 IST) against the production stack. No orders, exits, arming, mode changes, settings saves, logins, restarts or database writes were made. See the Safety attestation at the end.

| Deliverable | Path |
|---|---|
| This report | `REPORT.md` |
| Findings (53 rows) | `findings.csv` |
| Supertrend + invariants + sim parity | `cards/strategy-supertrend-and-invariants.md` |
| Snapback, Gamma Unwind, EMA Trend | `cards/strategy-others.md` |
| Strategy screens (11 UI cards, wireframes) | `cards/frontend-strategy-ui.md` |
| Strategy test results | `cards/developer-audit.md` |
| Preflight, state snapshots | `evidence/P0-preflight.md`, `evidence/state-snapshot-{start,end}.json` |
| Sign-in/loader screenshots (pre-scope-change) | `screenshots/j1-*.jpg` |

---

## 1. Executive summary (plain English)

**Is it safe to trade with today?** Nothing can trade right now, and that is by design:
- the process runs with `STERLING_LIVE_EXECUTION=false`
- the **global kill switch is ON** (the root control row has been HALTED since 27 Oct 2026, 21:22 IST)
- every strategy is in **MANUAL** (master AUTO off)
- Sterling's own books show zero open positions and zero open orders

The risk machinery around Supertrend is sound and well tested. I would **not** turn on real-money AUTO for any of the four strategies yet, for these reasons:
1. **Real money can be armed through a side door.** The "Algo Trade" switches for Gamma and Snapback save `auto_execute` with one click. There is no "real money" dialog and no readiness check. If the master AUTO switch is already on, that one click arms real-money entries. Per-entry safety checks still apply, so this is a consent and readiness gap, not a bypass of the entry gates (P1).
2. **The evidence doesn't support the defaults.** Supertrend's default and its "Production Preset" buy options. The repo's own 7.5-year study found 0 of 60 option-buying configurations profitable out of sample. Gamma has no out-of-sample evidence at all. EMA Trend's only measured result is negative, yet the UI calls it "inconclusive". Snapback's evidence fails its own promotion policy.
3. **Some limits shown to the user are not enforced live.** Snapback scalp's daily-loss %, trade cap and cooldown work only in backtests (P1). Its risk-per-trade input allows 5%, above Sterling's 2% cap (P1).
4. **Calibration misses trades.** `record_trade()` is not called on journal-owned live/sim closes, or when the exit price is unknown. This breaks a CLAUDE.md invariant (P1).

**No P0 was confirmed.** Two UI findings were reported as P0 candidates. I checked both against the backend and rated them P1, because all per-entry gates still run. The reasoning is in §4.

**Verdict by lens**
- **User:** 2.6/5. Arming is confusing (four controls write one flag). "Why didn't it trade?" can't be answered from the signal. Gamma screens are full of jargon.
- **Trader:** 2.8/5. Gates are solid, but the defaults ignore the evidence. Snapback scalp limits are cosmetic. Gamma sizing is a fixed lot count with the rupee risk never shown.
- **Developer:** 3.3/5. 6,059+ fixture tests pass. 3 stale tests fail and main CI is red. Six strategy UI components have no tests.

### Top 10 issues
| # | Sev | Strategy | Issue | ID |
|---|---|---|---|---|
| 1 | P1 | All | Per-strategy "Algo Trade" switches arm real-money AUTO in one click, with no confirmation and no readiness check (when master is on) | UI-ST-01-1 |
| 2 | P1 | Supertrend | `record_trade()` skipped on journal-owned and unknown-price closes (invariant FAIL) | ST-01 |
| 3 | P1 | Snapback | Scalp daily-loss / trade-cap / cooldown enforced only in backtest, but reported as live limits | SG-01 |
| 4 | P1 | Snapback | `scalp_risk_pct` allows 5% (> 2% cap) on a typed capital figure | SG-02 |
| 5 | P1 | Supertrend | Defaults and "sweep-validated" preset buy options despite 0/60 out-of-sample (OOS) evidence; disclosed only in Help | ST-02 |
| 6 | P1 | Gamma | One click on **B** places a real entry with no review step (Snapback has one) | UI-ST-08-1 |
| 7 | P1 | Supertrend | Signal detail page: Buy skips the board gate; **Sell** is always on and opens a short option | UI-ST-04-1/2 |
| 8 | P1 | Supertrend (sim) | Sim drawdown breaker uses static virtual capital, so prior-day losses are invisible | ST-03 |
| 9 | P1 | All | "Why wasn't this traded?" is not attached to the signal (raw `order_blocked` lines only) | UI-ST-03-1 |
| 10 | P1 | Tests/CI | Main CI and the Snapback release gate are red: 3 stale-fixture failures | DV-01 |

---

## 2. Strategy scorecard (1–5)

Scores come from the per-artifact cards. Backend scores reflect the deep-dives.

| Strategy / artifact | User | Trader | Developer | Avg |
|---|---|---|---|---|
| **Supertrend** engine (backend) | – | 3.5 | 4 | 3.8 |
| Supertrend settings (UI-ST-02) | 3 | 3 | 3 | 3.0 |
| Supertrend board (UI-ST-03) | 2 | 3 | 3 | 2.7 |
| Signal detail (UI-ST-04) | 3 | 2 | 2 | 2.3 |
| Impact calculator (UI-ST-05) | 3 | 3 | 2 | 2.7 |
| Setup chart (UI-ST-06) | 3 | 3 | 2 | 2.7 |
| **Gamma Unwind** runner (backend) | – | 2.5 | 3 | 2.8 |
| Gamma settings (UI-ST-07) | 2 | 3 | 3 | 2.7 |
| Gamma board (UI-ST-08) | 2 | 2 | 3 | 2.3 |
| **EMA Trend** engine (backend, paper-only) | – | 3 | 4 | 3.5 |
| EMA Trend settings (UI-ST-09) | 3 | 3 | 3 | 3.0 |
| **Snapback** dispatcher (backend) | – | 2.5 | 3.5 | 3.0 |
| Snapback settings + scalp (UI-ST-10) | 3 | 3 | 3 | 3.0 |
| Snapback board (UI-ST-11) | 3 | 3 | 3 | 3.0 |
| Mode selector / ALGO arming (UI-ST-01, shared) | 2 | 2 | 2 | 2.0 |
| **Area average** | **2.6** | **2.8** | **3.3** | **2.9** |

---

## 3. Invariant results (CLAUDE.md §C, items relevant to these four)

Full table with file:line and test names: `cards/strategy-supertrend-and-invariants.md` §3 and `cards/strategy-others.md` §4.

| # | Invariant | Result | Key evidence |
|---|---|---|---|
| 1 | Supertrend entry only via `service.py::_make_place_cb._cb` | **PASS** | only auto caller `service.py:2950`; other `submit_entry` callers are manual |
| 2 | Correlation: finalized 1H closes, ≤1/bar (`bar_ts_ms`), every scan pass | **PASS** | `state.py:465-475`, `scanner.py:86-105`; `test_correlation_feed_ignores_repeated_bar` |
| 3a | `DrawdownCircuitBreaker.update()` first in `_cb` | **PASS (qualified)** | first *risk* gate `service.py:1043-1066`. A few structural refusals (broker mode, health, stop mode) come first and don't update state |
| 3b | Breaker fed account equity, never F&O margin | **PASS live / gap in sim** | `service.py:604-640`; sim `opening_balance` = static capital (ST-03) |
| 3c/d | HALT/RESET blocks; `wire_risk_infra` default True | **PASS** | `schemas.py:608`; `test_wire_risk_infra_defaults_on`, latch tests |
| 4a | Daily loss = realized + unrealized MTM, blocks entries | **PASS (auto)**; manual live % check realized-only (ST-06) | `service.py:1103-1116` vs `:398-400` |
| 4b | Exits never blocked | **PASS** | `safety_supervisor.py:333-344`; `test_mtm_breach_blocks_entries_never_exits` |
| 4c | `flatten_on_breach` default False via `monitor._exit_position` | **PASS** | `live_safety.py:77`; snapshot shows `false` for every sim tenant |
| 5 | `risk_pct` ≤ 2.0 at every input surface | **PASS backend (Supertrend) / FAIL Snapback scalp / UI drift** | clamp `schemas.py:616-631`; Snapback `scalp_risk_pct` ≤5 (`snapback/config.py:698`, SG-02); UI max 25 (ST-04) |
| 6 | `record_trade()` on every Supertrend close | **FAIL** | `execution_lifecycle.py:600-640` closes without calibration; `monitor.py:1494` passes no exit price (ST-01, lead-verified) |
| 7 | Walk-forward no lookahead | **PASS (Inferred)** | Snapback IS-only selection `engines/snapback/walkforward.py:78-130`. EMA setups causal (`features.py:101-117`). No Supertrend walk-forward in app code |
| 8 | Sensitivity sweep not implemented; nothing implies it | **PASS code / FAIL docs** | `db.save_sensitivity` has no callers; `docs/ai/rules.md:113-119` claims a weekly sweep (ST-07) |
| 9 | Per-user breaker/tracker in `state.py`; `CalibrationService` only via `get_calibration_service` | **PASS** | `state.py:39-43`; provider `positions.py:511-523` |
| 10a | Live auto-entry needs `max_daily_loss_pct` + broker stop | **PASS Supertrend**; **PARTIAL Snapback** (broker stop required; no own daily-loss requirement, relies on the account breaker) | `service.py:1011-1034`; `snapback_plan_producer.py:424-427` |
| 10b | Gamma live swing refused | **PASS** | `gamma_move_runner.py:555-559`, adoption `:3364-3370`; `test_live_swing_entry_is_fail_closed_without_reference_broker_stop` |
| 10c | Entries refused outside market hours / stale data | **PASS Supertrend, Snapback, EMA**; **PARTIAL Gamma** (180 s staleness + cutoff, but no explicit session/holiday check in `arm`, SG-10) | `service.py:896-945`; `snapback_dispatcher.py:183-191`; `ema_trend/execution.py:128-133` |
| – | EMA Trend can never send a real order | **PASS** (3 independent layers) | `require_virtual`, `execution_mode: Literal["PAPER"]`, `release_scope.may_originate` sim-only |

**Simulation parity (SIMULATION_MODE.md invariants 1–5):**
- **PASS on isolation.** `SimulatedKiteClient` has an allowlist and refuses unknown names. Sim and live uids never resolve to each other. Kill-switch, login and live daily-loss routes return 403 in the Simulation view, and the route-walk test passes.
- **Parity gaps:**
  - ST-03: the sim breaker uses static capital as the opening balance.
  - ST-09: sim skips the day-one envelope and the lot ceiling.
  - SG-05: Snapback Simulation AUTO is refused while `STERLING_LIVE_EXECUTION=false`, because there is no sim exemption, unlike Gamma and EMA.
  - ST-10: calibration statistics are pooled across live and sim tenants.
  - ST-08: `SIMULATION_MODE.md:150` says the kill switch never applies to sim, but the code and tests apply the root kill switch to sim.

---

## 4. P0 triage (why nothing is rated P0)

| Candidate | Raised by | Lead verification | Rating |
|---|---|---|---|
| Gamma **B** one-click real entry | UI agent | `config.py:195-210` → `gamma_move_runner.arm` (`:595-720`) runs the enabled check, the legacy and P&L-reconciliation holds, tier, 180 s stale gate, duplicate-holding check, lot size, freeze qty, `hold_gate` (swing refused, monitor stop refused), `_safety` (`assert_safe_to_trade` incl. daily loss and kill switch), then the canonical `submit_entry`. It is a deliberate manual buy that passes every gate. The defect is the missing review step. | **P1** |
| Per-strategy Algo Trade switches arm real money without dialog/readiness | UI agent | `PUT /gamma-move` (`config.py:56-75`) and `PUT /snapback` (`:767-791`) write `auto_execute` with no `autoexec_enable_blockers`. That check only gates master off→on (`kite_engine/service.py:2398-2408`, `kite_engine.py:200-215`). So with master on, one click arms a strategy without the readiness preflight. Every entry still goes through canonical admission, which covers the same conditions: unresolved intents, recovery state, reconciliation flags, kill switch, daily loss. Not reachable today (master off, live execution off). | **P1 (high)**. Fix before anyone turns master AUTO on |

---

## 5. Per-strategy findings and redesign

### 5.1 Supertrend
**Spec:** on finished hourly Heikin-Ashi bars, three SuperTrend lines (21/1, 14/2, 7/3) agree → buy the nearest-money call (green) or put (red), skipping contracts in the T-1 expiry window. Liquidity filter: spread ≤5%, OI ≥500. Size: lots so the stop loses ≤ `risk_pct` (≤2%) of F&O capital, capped by `max_lots`. Stop: the SuperTrend line translated to an option premium, held as a broker GTT. Exits: trailing, first red line, or T-1 expiry.

**Evidence:** `docs/kite_st_permutation_backtest.md:18-29`: 0 of 60 option-buying configurations net-positive OOS. Only the delta-1 (futures-like) variant had profit factor 1.05–1.15.

**Key findings:** ST-01, ST-02, ST-03, ST-04/UI-ST-02-1 (UI allows 25%, backend silently clamps to 2%), ST-05, ST-06, UI-ST-03-1/2/3/4, UI-ST-04-1/2/3, UI-ST-05-1/2.

**Redesign:**
- **Evidence banner wherever money can be armed.** Show it on the mode selector and the Production Preset: "Buying options on this signal lost money after costs in our 7.5-year test (0 of 60 settings). Futures-style: small positive." Rename the preset; stop calling it "sweep-validated".
- **"Why not traded" line on every board row.** Built from the structured refusal codes `_cb` already produces (`service.py:976-1059`), e.g. "Not traded — daily loss budget used (₹1,480 of ₹1,500)".
- **One ticket builder.** Use the board's eligibility gate on the signal detail page too, and remove Sell from the signal detail.
- **Accurate badges.** The timeframe badge should come from `signal_timeframe_minutes`. The ALGO chip should show the real mode (Off / Practice / Real money).
- **Confirm before changing live exits.** The board's EXIT dropdown should ask "Applies to N live positions", or move into settings.
- **Impact calculator.** Use the quote timestamp with a stale tint, and add a charges row (STT, brokerage, exchange, GST, stamp).

```
┌ Supertrend · NIFTY 24500 CE ───────────── [Real money ●] ┐
│ Signal 11:15 (finished 1H bar)  3/3 lines green          │
│ Plan: buy 2 lots @ ₹142  stop ₹118  risk ₹1,560 (0.9%)   │
│ Status: NOT TRADED — kill switch is ON (since 27 Oct)    │
│ Evidence: option-buying lost money OOS (0/60) [details]  │
│ [Review ticket…]                          (no Sell here) │
└──────────────────────────────────────────────────────────┘
```

### 5.2 Gamma Unwind
**Spec:** watches the highest-OI out-of-the-money option near daily supply/demand zones.
- On closed 5-minute bars: OI falls from its peak while volume builds in a tight base (E2). A live tick breaking the base fires E1.
- Four gates grade the signal; only 4/4 ("ENTRY") can trade, at a fixed lot count.
- Targets: +20% (stop moves to entry), then +40%.
- Contracts with ≤1 day to expiry are traded intraday; live swing trades are refused.

**Evidence:** 15 incomplete sessions, one underlying ("not statistical evidence"). There is **no** OOS or net-of-cost evidence, and the release gate G7 is not passed.

**Key findings:** UI-ST-08-1, UI-ST-07-1, SG-09 (jargon: E1/E2/D68/HOI/`strategy.yaml`), SG-10 (no session/holiday check in `arm`), SG-11 (no live spread or quote-age check before the limit buy), SG-12 (fixed lots, rupee risk never shown), SG-13.

**Redesign:**
- The **B** button opens a review sheet (same component as Snapback) showing contract, lots, limit, stop, ₹ risk, real vs virtual.
- Settings split into **Basic** (on/off, lots, "max ₹ risk per trade") and **Advanced** (reference-spec knobs), each with a plain label.
- Show "Evidence: not enough data to judge" next to the mode selector.

```
┌ Review Gamma entry ─────────────── REAL MONEY ┐
│ RELIANCE 2900 CE · 1 lot (250) · limit ₹18.40 │
│ Stop ₹15.10 (base low) → max loss ≈ ₹825      │
│ Spread now 0.4% · quote 2 s old               │
│ [Cancel]                    [Place real order]│
└───────────────────────────────────────────────┘
```

### 5.3 EMA Trend (paper-only)
**Spec:** daily EMA-10/21 bullish cross, then entry on a retest or on a tight-box breakout, with weekly SuperTrend as context. Stop below the last confirmed swing low. Partial exits at 4R and on closes below the EMAs. Sized ≤0.5% of a paper allocation. **Practice money only.**

**Soundness:** no lookahead found. Sizing and cost handling are careful.

**Evidence:** −₹15,431 over 25 overnight trades. The UI says "inconclusive" (SG-15).

**Key findings:** SG-14 (live-readiness UI on a paper-only engine), UI-ST-01-3 (mode selector offers ALGO, shows a real-money warning, then the server refuses), SG-15, SG-16/UI-ST-09-2 (risk entered as decimal fractions).

**Redesign:**
- Lock the mode selector to **Off / Practice** with the label "Practice only — cannot place real orders".
- Show the measured result plainly: "Last 25 practice trades: −₹15,431".
- Enter risk as a % with the ₹ equivalent shown.

### 5.4 Snapback (+ scalp)
**Spec:**
- **Swing:** a stock closes through its 20-day high while stretched ≥1.5 ATR above its mean, with the index weak → buy a 40–60 DTE put (~0.70 delta) and short an index future as a hedge. Fixed premium stop at the broker; time stop or target exit.
- **Scalp:** a closed-bar 2-SD band break that reverses back inside the band → buy the option, with point-based target/stop/trail.

**Evidence:** 198 modelled swing trades, CI crosses zero, DD −13%. This fails its own promotion policy (≥300 trades, DD ≤10%). Option prices are modelled, not historical.

**Key findings:** SG-01, SG-02, SG-03 (PCR/OI/VWAP toggles do nothing), SG-04, SG-05, SG-06, SG-07 (scalp inherits 40–60 DTE defaults), UI-ST-10-1, UI-ST-11-1 (review dialog always says "real" and sends `LIVE`), UI-ST-11-2.

**Redesign:**
- **Effective limits panel.** Show the *binding* limits: account daily-loss ₹, `MAX_RISK_PCT` 2%, broker equity (not a typed capital figure). Grey out or remove the scalp-only limits until they are enforced live.
- **Drop no-op filters.** Remove the PCR/OI/VWAP toggles, or mark them "not implemented".
- **Scalp defaults by lane.** Give scalp its own expiry defaults (weekly/near expiry) instead of 40–60 DTE.
- **Honest review dialog.** Word it by book ("Practice order" vs "Real order") and preview the plan before publishing.

### 5.5 Cross-cutting: one arming control, one status language

Today four controls write the same AUTO flag:
- the mode selector (with a real-money dialog)
- the per-strategy "Algo Trade" switches
- the master switch in Automatic rules
- the Gamma settings "Algo execute" switch

**Proposal:** keep only the **mode selector** as the way to arm, and turn every other switch into a read-only status chip linking to it. Server side, run `autoexec_enable_blockers`-style readiness on *every* per-strategy AUTO flip, not just the master.

Status language (same words and colours on boards, settings, Telegram):

| State | Label | Colour |
|---|---|---|
| Not trading automatically | **Off** | grey |
| Virtual money | **Practice** | blue, 🧪 |
| Real money, armed | **Real money** | red-orange, ● |
| Blocked by safety | **Paused — <reason>** | amber (e.g. "Paused — kill switch ON") |

---

## 6. User path: signal → explanation → why blocked

| Strategy | Find signal | Understand it | Why blocked? | Verdict |
|---|---|---|---|---|
| Supertrend | Board row | Signal detail + impact calculator (gross, fetch time) | Only Engine Terminal `order_blocked` lines, sometimes raw codes | Dead end for "why not traded" |
| Gamma | Board row | Gate grades (jargon) | Disabled Buy shows `entry_gate` reason; skips journaled | Good |
| EMA Trend | Settings/board | Setup codes (`WAITING_FOR_RETEST_OR_BOX`…) | Stored blockers; codes not translated | Partial |
| Snapback | Board | Plan detail | Short code + plain text from `/live-readiness` | Good, but reports scalp limits that are not live |

---

## 7. Tests (actual results, fixture-only, from the audit worktree)

| Suite | Result |
|---|---|
| Supertrend / risk / execution backend | 1,285 passed |
| Risk limits | 32 passed, 2 skipped |
| Risk/daily-loss/correlation/live-safety/walk-forward (16 files) | 477 passed |
| Gamma Unwind | 324 passed (+41 production/snapshot) |
| EMA Trend | 426 passed |
| Simulation | 705 passed, **2 failed**, 5 skipped |
| Snapback | 3,287 passed, **1 failed**, 1 skipped |
| Frontend `tsc --noEmit` | exit 0 |
| Frontend vitest (strategy/risk/sim, 84 files) | 844 passed. Separate run of strategy screens: 154/156, the 2 EmaTrendSettings failures were timing flakes and passed when rerun |

Failures, all deterministic stale fixtures (DV-01):
- `test_tenancy_alerts.py` ×2: the Telegram route table is missing from the fixture.
- `test_snapback_fault_injection.py::test_an_alert_transport_outage_does_not_fail_the_evidence_cycle`: the fake object lacks `directory`, which #565 now requires.

`gh run list` shows main CI and snapback-release-gate red (2026-11-12). Coverage gaps:
- no test that the drawdown breaker runs first in `_cb` beyond one directional test
- no tests for SignalDetailPane, SignalImpactCalculator, impactMath, SetupChart, SuperTrendEnginePanel or SnapbackScalpSettings
- the EMA live observer is untested

Commands are in the cards.

---

## 8. Roadmap

**Quick wins (≤1 day)**

| Item | Lens | Sev | Effort | Files | Verify |
|---|---|---|---|---|---|
| Server: run readiness check on every per-strategy `auto_execute` off→on (gamma/snapback PUT) | Trader | P1 | S | `api/v1/endpoints/config.py`, `kite_engine/service.py` | test: PUT `/gamma-move {auto_execute:true}` with an unresolved intent → 409 |
| Gamma B → review dialog | User | P1 | S | `GammaMoveBoard.tsx`, `useGammaMove.ts` | vitest: one click opens dialog, no mutate |
| Clamp `scalp_risk_pct` to `MAX_RISK_PCT` | Trader | P1 | S | `engines/snapback/config.py:698`, `SnapbackScalpSettings.tsx` | test: 5 → 422 / clamp 2 |
| Calibration on journal close + unknown-price path | Dev | P1 | S | `execution_lifecycle.py`, `monitor.py` | test per close path asserts one `record_trade` |
| Fix 3 stale fixtures; CI green | Dev | P1 | S | `test_tenancy_alerts.py`, `test_snapback_fault_injection.py` | `pytest` both files pass |
| Remove Sell / reuse board gate on SignalDetailPane | Trader | P1 | S | `SignalDetailPane.tsx` | vitest |
| risk % input max=2 with stated cap | User | P2 | S | `TradeRulesPanels.tsx:391` | vitest |
| EMA: lock mode to Off/Practice; show measured result | User | P2 | S | `StrategyModeSelector.tsx`, `EmaTrendSettings.tsx` | vitest |
| Fix docs: sensitivity sweep, kill switch in sim, Snapback scalp lanes | Dev | P2 | S | `docs/ai/rules.md`, `SIMULATION_MODE.md`, `STRATEGIES.md` | read-through |

**Next (≤1 week)**
- **Single arming control.** All other switches become read-only (UI-ST-01-1). M.
- **"Why not traded" per signal.** Structured refusal codes go into the signal store and the board row (UI-ST-03-1). M.
- **Enforce or remove Snapback scalp limits.** Scalp daily-loss, trade cap and cooldown get enforced in `origination_blockers`, or are labelled research-only (SG-01). M.
- **Sim parity fixes.** Sim opening balance = start-of-day cash (ST-03); apply the day-one envelope to sim (ST-09); Snapback sim exemption from `STERLING_LIVE_EXECUTION` (SG-05). S–M.
- **Evidence banners.** On the mode selector and the Supertrend preset (ST-02). S.
- **Gamma market check.** Session/holiday check in `arm` and a live spread/quote-age check before the limit buy (SG-10, SG-11). S.

**Later**
- **Supertrend default vehicle.** Revisit it (futures-like) based on the evidence.
- **Gamma sizing.** Risk-based sizing with a ₹ cap (SG-12).
- **Snapback evidence.** Real option-price history for Snapback, to reach its promotion policy.
- **Calibration split.** Separate calibration by tenant/mode (ST-10).
- **Uniform status colours.** Status language and colour tokens across all strategy surfaces and Telegram.

---

## 9. Limitations

- **No authenticated UI.** Sign-in is forbidden, so strategy screens were audited from code and mocked component tests. No live click counts, screenshots of strategy screens or dark-mode contrast checks.
- **Backend reads.** All data routes need auth; only `GET /health` was exercised. State came from SQLite opened read-only (`mode=ro`, `query_only`).
- **Broker-side state not visible.** Zerodha positions, orders and GTTs could not be read.
- **Graph gaps.** code-review-graph has no nodes for this worktree, and `tests_for` undercounts closures, so traces used targeted reads. v3 modules were not grepped; `calibration.py` was read only at located line ranges.
- **Prior to scope change:** the loader/sign-in screens were viewed (screenshots kept). The ledger/reconciliation agent was stopped; no ledger is delivered.
- **Verified vs Inferred** (findings.csv): 16 Verified (ran, observed, or code-checked by the lead), 37 Inferred.

---

## 10. Safety attestation

- **Start snapshot** (12:0x IST) and **end snapshot** (12:22 IST) are in `evidence/state-snapshot-*.json`. Each was taken read-only from `backend/sterling_paper.db` and covers:
  - execution control rows (kill switch / operator states)
  - hashes of all strategy, risk and daily-loss config values
  - extracted AUTO/stop/risk flags
  - open positions, sim positions/orders/GTTs, order intents, broker inventory, EMA settings and armed signals
- **Diff: IDENTICAL** in all four sections (`execution_control`, `config_hashes`, `config_flags`, `counts`). Strategy modes are MANUAL before and after; the kill switch is ON before and after; positions and orders are 0 before and after.
- **Backend restart during the audit (not by this session).** The production backend was restarted at **12:09:55 IST** through `systemctl restart`, with the supervisor logging `reason=unrecorded`.
  - None of the five subagent transcripts contains a `systemctl` command.
  - No test in the strategy suites calls the real `systemctl`. The supervisor tests stub it; lifecycle tests use injected steps.
  - The same unrecorded restart happened at **11:42:28 IST** and 06:09 IST, before this session began. `deploy_pending=258dbe8b3a9e` was set each time.
  - Operator state was unchanged by the restart (snapshot identical).
  - Recommendation: find which tool restarts the backend during market hours without writing a restart-reason note.
- I explicitly confirm that this session placed no orders, made no exits, armed or disarmed nothing, changed no strategy mode, saved no settings, entered no credentials, did not log in or out, and performed no restarts, deploys, merges, migrations or database writes.
  - Only `GET /health` was sent to the backend; the UI pages viewed were the unauthenticated sign-in and loader.
  - The only repo writes are this folder and the pending tracking record in `docs/ai/pending-tracking-updates.md`.
- **Tracking:** the live KITE > To-do was not written, because `scripts/sterling_todo.py` writes the production DB. Durable fallback `pending:e2e-audit-20261113` is recorded and needs reconciliation by a session allowed to write the DB.
