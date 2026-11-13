# Frontend — Strategy UI cards (Supertrend · Gamma Unwind · EMA Trend · Snapback)

Auditor: UI subagent · 2026-11-13 (market hours) · method: code reading of `frontend/src` in the audit worktree, backend cross-checks by file:line, mocked vitest (jsdom, hooks mocked, no network). No sign-in, no live UI, no non-GET requests, no screenshots taken (no mocked Playwright run — skipped as not needed for the code findings).

Scope (narrowed by the lead mid-task): the UI of four strategies plus each strategy's mode selector / sim-vs-live labelling as it appears on those screens. Shell, navigation, trading panes, risk/ops, info, Price Rules, archived, scans and the 2026-11-08 ledger reconciliation were **not** audited.

Scores are 1–5 per lens (User / Trader / Developer). Verified = ran/observed (test output, exact code path traced end-to-end); Inferred = read from code only.

**Tests run (Verified):** `vitest run` on 10 strategy-UI files → 156 tests; combined run 154 passed / 2 failed. Re-run in three smaller groups: all 156 passed. The 2 failures (`EmaTrendSettings.test.tsx` near line 152, `findByRole('checkbox', { name: 'NSE:VOL…' })`) are timing-flaky under parallel load, not a product defect.
**No tests exist** for `SignalDetailPane.tsx`, `SignalImpactCalculator.tsx`, `impactMath`, `SetupChart.tsx`, `SuperTrendEnginePanel.tsx` or `SnapbackScalpSettings.tsx` (fd over `src/**/*test*`).

---

## Cross-cutting: one flag, four switches (applies to every strategy below)

The automatic-entry arm for a strategy has two parts: the master `auto_execute` (engine config) and the strategy flag (`supertrend_auto_execute`, Gamma's and Snapback's `auto_execute`). See `backend/app/services/simulation/mode.py:9-11,130-166`. The UI writes these same flags from **four places, with four different levels of friction**:

| Surface | What it writes | Friction before real money is armed |
|---|---|---|
| Trading Config → AUTOMATIC ENTRY `MANUAL/ALGO` (`TradingModeControls.tsx:299-306,384-409`) | master `auto_execute` | Confirm modal. Re-checks readiness and is **disabled while blockers exist**. Says "your Zerodha account". |
| Trading Config → STRATEGY MODE `MANUAL/ALGO` (`sim/StrategyModeSelector.tsx:170-183`) | strategy flag via `PUT /sim/strategy/{s}/mode` | Red dialog: "switch to ALGO (real money) … Any losses are real." |
| Automatic rules → "Algo Trade by signal-board strategy" switches (`TradeRulesPanels.tsx:318-343` → `hooks/useAlgoToggles.ts:50,60,70`) | the **same** strategy flag | **One click, saved immediately, no dialog.** |
| Automatic rules → master `OFF/ON` toggle (`TradeRulesPanels.tsx:307-313`, staged via `config/engineConfigDraft.tsx` `useStagedConfigPatch`) | master `auto_execute` | Toggle + Apply. **No real-money dialog and no readiness-blocker gate.** |
| Gamma settings → "Algo execute" switch (`GammaMoveSettings.tsx:90-92`) | Gamma `auto_execute` (= strategy flag) | Switch + Apply. No dialog. |

The words are not consistent either. The backend calls it `AUTO`, the UI shows `ALGO` (`StrategyModeSelector.tsx:100,125`), and the same thing is also called "Algo Trade", "Algo execute", "Automatic entry" and "automatic paper entry" (EMA). The board's guide tells users to arm ALGO through the **frictionless** path: "Tools → Connect → Algo Trade → turn ALGO on for this strategy" (`board/StrategyGuide.tsx:49`).

**Clicks from home to arm real-money automatic entry for one strategy:** about 4 (Tools → Connect → Algo Trade → switch). That path shows no dialog. The guarded path through Trading Config takes about 5 and ends in a dialog. (Inferred from the guide text and the panel composition. Live navigation was not walked because sign-in is forbidden.)

---

### [UI-ST-01] Strategy mode selector & ALGO arming (all four strategies)
Where: Trading Config `StrategyModeSelector` (`components/sim/StrategyModeSelector.tsx`), Automatic rules switches (`TradeRulesPanels.tsx:245-343`), `useAlgoToggles.ts`, per-strategy settings switches.
Purpose: choose, per strategy, whether nothing trades by itself (MANUAL), it trades virtual money (SIMULATION) or real money (ALGO).
Who/when: owner, before market or when changing posture.
Scores: **User 2 · Trader 2 · Developer 2**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | **P0 cand.** | U/T | Real-money arming of a strategy can be done with a single click on a switch that has no real-money dialog. The same flag in Trading Config needs a red "real money" confirmation. `TradeRulesPanels.tsx:334-339` calls `algo.toggle()` → `useAlgoToggles.ts:50/60/70`, which runs `mutate` immediately. Compare the gated path at `StrategyModeSelector.tsx:170-183`. Backend gates still apply to each entry. | Inferred (code path traced) |
| 2 | P1 | T | The Automatic-rules master `OFF/ON` toggle (`TradeRulesPanels.tsx:307-313`) arms master ALGO through draft+Apply. It skips `TradingModeControls.confirmEnableAuto`, which refuses when `readiness.blockers` exist (`TradingModeControls.tsx:131-139,388`). So the client-side "Blockers Exist" gate can be bypassed. | Inferred |
| 3 | P2 | U | The selector offers `ALGO` for **EMA Trend** (`useSim.ts:26` lists `ema_trend`; the filter at `StrategyModeSelector.tsx:107` hides only SIMULATION). Clicking it opens a dialog that says "will place REAL orders on your Zerodha account". The server then refuses: `mode.py:337-338` `ema_trend_paper_only`. The user sees a real-money warning for something that cannot happen, then an error. | Inferred |
| 4 | P2 | U | Copy contradicts itself. `MANUAL` reads "Off. Nothing is traded automatically." (`StrategyModeSelector.tsx:22`) in one place and "MANUAL: you place every trade yourself." (`TradingModeControls.tsx:299`) in another. The heading says "ALGO means Sterling places real-money trades for you" (`TradingModeControls.tsx:338`) while SIMULATION, the third option, is hidden unless already active (`:107`). | Inferred |

Redesign: keep **one** arming control per strategy: the StrategyModeSelector row. Make every other switch a read-only chip that links to it ("ALGO · real money — change in Trading Config"). Arming ALGO should always go through the same dialog and readiness re-check, and always show "Off / Practice (virtual) / Real money" with the master state inline. Remove ALGO from EMA Trend (show "Paper only" as a locked badge). Effort M · risk low (removes write paths).

```
STRATEGY MODE                         master ALGO: ● ON  (blockers: 0)
Supertrend   [ Off | Practice | REAL MONEY ]   ← one control, always confirms
Snapback     [ Off | Practice | REAL MONEY ]
Gamma Unwind [ Off | Practice | REAL MONEY ]
EMA Trend    [ Off | Practice ]  PAPER ONLY 🔒
```

---

### [UI-ST-02] Supertrend settings (SuperTrendEnginePanel + Automatic rules sizing)
Where: Connect → SuperTrend (`components/kite/SuperTrendEnginePanel.tsx`), Automatic rules position size (`TradeRulesPanels.tsx:370-420`), `StrategyModeInfo.tsx`.
Purpose: what Supertrend scans, how its trades exit, how big automatic entries are.
Scores: **User 3 · Trader 3 · Developer 3**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P2 | T/D | The `risk_pct` input allows **0.1–25** in steps of 0.5 (`TradeRulesPanels.tsx:391`). The backend silently clamps to **2.0** (`engines/sterling_kite_engine/schemas.py:374` `MAX_RISK_PCT=2.0`, validator `:616-631`). A user can enter 5. The summary shows "5% risk" until Apply, then the value changes to 2 without explanation. The cap is never stated. | Inferred |
| 2 | P2 | T | Holding-time copy disagrees across pages. The panel hint says "Overnight holds up to 3 days, never over weekends" (`SuperTrendEnginePanel.tsx:128`). `StrategyModeInfo.tsx:9-10` says "Up to 3 trading sessions" (overnight) and "Up to 15 trading sessions" (swing). The production preset says "48-bar time stop", "Time Stop 48" and "48-hour limit" in three different strings (`TradingModeControls.tsx:156,352,467`). | Inferred |
| 3 | P3 | U | Jargon: Heikin-Ashi, DTE, "exit counter", "One-Red", "trail tightness", "ADX", "ATR pct'ile", "derivatives pass", "warm up". | Inferred |
| 4 | P3 | D | No unit test for `SuperTrendEnginePanel.tsx`. Its 640px responsive rules are an inline `<style>` (`:324-331`). | Verified (fd) |

Plain wording: Heikin-Ashi → "smoothed candles"; DTE → "days to expiry"; exit counter / One-Red → "close when 1 (or 2) of the 3 lines turns red"; trail → "moving stop"; ADX → "trend strength"; warm-up → "needs 21 finished candles before the first signal".
Redesign: risk input `max=2 step=0.1`, plus inline text "Sterling caps risk at 2% per trade". One source of truth for holding limits: render the `StrategyModeInfo` table row instead of a hand-written hint. Effort S.

---

### [UI-ST-03] Supertrend board (SterlingKiteEnginePane, expiry wrapper, SuperTrendSharedBoard, shared SignalBoard)
Where: Signals dock → SuperTrend (`SterlingKiteEnginePane.tsx`, `SterlingKiteEngineWithExpiry.tsx` (pass-through only), `SuperTrendSharedBoard.tsx`, `board/SignalBoard.tsx`, `board/supertrendAdapter.ts`, `board/useBoardRowActions.tsx`, `board/BoardTicket.tsx`).
Purpose: list today's Supertrend setups, let the user buy one manually, show what ALGO would buy.
Scores: **User 2 · Trader 3 · Developer 3**

User path **signal → explanation → why blocked**:
1. The row shows status, plus an `ALGO`/`NOT ALGO` chip in 8px type (`SignalBoard.tsx:455-465`).
2. Opening the row shows `BoardDetailPane` with a single `signal.reason` paragraph (`BoardDetailPane.tsx:130-138`).
3. The B button is disabled with the hint `blocked || signal.reason || 'This row is not execution eligible.'` (`useBoardRowActions.tsx:55,79`).
4. Why ALGO did **not** take the trade (drawdown breaker, daily loss, health, unreconciled P&L) appears only as `order_blocked` lines in the Engine Terminal (`kite_engine/service.py:976-1059` `state.log(uid,'order_blocked',…)` → `EngineTerminal.tsx:45`). It is not linked to the row. Some reasons are raw codes such as `unreconciled_exit_or_pnl`.

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P1 | T | **"Why no trade" is not answerable from the signal.** `executionEligible` combines about 10 conditions (`supertrendAdapter.ts:455-468`). When `reason` is empty the UI shows generic text ("A fresh armed entry signal is required." / "Use the strategy-owned Buy action.", `BoardTicket.tsx:142-147`). Automatic-entry refusals live only in the terminal log. | Inferred |
| 2 | P2 | T | The `ALGO`/`NOT ALGO` chip shows even when the strategy is MANUAL and master ALGO is off. It means "would pick", not "will trade" (`SignalBoard.tsx:455-465`), and nothing on the board shows the strategy's actual mode (no `useIsSimulation` or mode read in `SterlingKiteEnginePane.tsx`). | Inferred |
| 3 | P2 | T | The header badge is hard-coded `1H` (`SterlingKiteEnginePane.tsx:1111,1158`), while `horizon_mode` can be 1/3/5/15/30-minute (`SuperTrendEnginePanel.tsx:129-141`). The board then shows the wrong candle size. | Inferred |
| 4 | P2 | U/T | The board-header `EXIT` dropdown changes the exit rule "applied to every live SuperTrend position" on a single menu pick, with no confirm or undo (`SterlingKiteEnginePane.tsx:1176-1190`, `InlineDropdown` `:540-640`). The control is 22px high with 9px text. | Inferred |
| 5 | P3 | U | Replay provenance banner is good (`:1239-1260`). Sim vs live depends only on the global `SimBanner` / `SimFullscreenTag`. The board itself has no book label. | Inferred |

Redesign: add a **"Why not traded?"** line to every row and detail, built from structured reason codes. Today's `order_blocked` events would be keyed by signal id, and every code translated to plain words. Replace `ALGO/NOT ALGO` with a mode chip ("Manual · ALGO would pick this" / "ALGO armed · real money"). Bind the `1H` badge to `signal_timeframe_minutes`. Move EXIT into settings, or confirm it ("Changes exits for 3 open positions"). Effort M.

```
┌ SUPERTREND · 15m HA · ALGO: OFF (Manual) · BROKER BOOK ─────────────┐
│ RELIANCE 3000 CE  ARMED   entry 41.2  stop 33.0   [B]               │
│  └ Why not traded: Daily loss limit reached (₹4,812 of ₹5,000)      │
│ TCS 4200 CE       ARMED   — no stop in force —   [B disabled]       │
│  └ Why not tradable: no stop below the live price                   │
└─────────────────────────────────────────────────────────────────────┘
```

---

### [UI-ST-04] SignalDetailPane (Supertrend signal detail page)
Where: row → detail (`components/kite/SignalDetailPane.tsx`).
Scores: **User 3 · Trader 2 · Developer 2**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P1 | T | **Buy here skips the board's eligibility gate.** Buy is disabled only when `isActive === false` (`:200`, `:637`). The board also requires a stop in force below the price, same session, not superseded, and so on (`supertrendAdapter.ts:455-468`). A row that is blocked on the board is buyable from its detail page. | Inferred |
| 2 | P1 | T | **Sell is always enabled** (`:201`, `:269`), even on ended signals. It opens a SELL order window on an option, which would write (short) an option from a long-only strategy view. The order window still confirms, but this control has no reason to exist here. | Inferred |
| 3 | P2 | T/D | Detail orders are tagged `DIRECTIONAL_SIGNAL` (`:150`) and carry no `planStop` or `fromSignal`. The board sends `tag: SUPERTREND`, `planStop`, `fromSignal` (`useBoardRowActions.tsx:60-72`). The calculator Buy (`:637-643`) sends no stop at all. Same signal, three different tickets. | Inferred |
| 4 | P3 | D | The `onMore` button is a no-op (`:203`). No tests for this 695-line file. | Verified (fd) / Inferred |

Redesign: render the detail's actions through `useBoardRowActions.renderTrade` (one gate, one ticket shape), remove Sell, and show the same "Why not tradable" line. Effort S.

---

### [UI-ST-05] Signal impact calculator
Where: detail → "Trade Impact Calculator" (`SignalImpactCalculator.tsx`, `impactMath`).
Scores: **User 3 · Trader 3 · Developer 2**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P2 | T | "as of" shows the browser fetch time (`dataUpdatedAt`, `SignalDetailPane.tsx:636` → `:327-330`), not the time of the quote or greeks. A cached backend snapshot looks fresh. | Inferred |
| 2 | P2 | T | Figures are gross. There are no charges (brokerage, STT, exchange fees). The disclaimer covers greeks and IV only (`:342`). Snapback, by contrast, prices costs explicitly. | Inferred |
| 3 | P3 | D | No tests for `impactMath`, `computeRow` or the R-multiple presets (`:145-148`). | Verified (fd) |

Redesign: label "Before charges", add an estimated-charges row, and show the quote's own timestamp with a stale tint after 60 s. Effort S.

---

### [UI-ST-06] Setup chart
Where: `SetupChart.tsx` (104 lines). Scores: **User 3 · Trader 3 · Developer 2**
- P3 · Hard-coded colour `#f59e0b` and the series title "exit thresh (ex: 2-red)" (`:61`). These are not theme tokens or plain words. No loading, empty or error state, and no test. (Inferred)
- Redesign: use `--k-amber`, the title "Exit line (2 red)", and an empty state ("No candles yet — needs 21 finished candles"). Effort S.

---

### [UI-ST-07] Gamma Unwind settings
Where: Connect → Gamma Unwind (`GammaMoveSettingsPanel.tsx` → `GammaMoveSettings.tsx`). Scores: **User 2 · Trader 3 · Developer 3**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P1 | T | The "Algo execute" switch (`:90-92`) writes the same flag as the strategy mode AUTO (`mode.py:141-143`). It saves on Apply with no real-money wording (see UI-ST-01). | Inferred |
| 2 | P2 | U | Very heavy jargon: "Daily zones → HOI-1 → hidden E2 → live E1 → four-gate tier" (`:72`), "Pine-style", "Wilder/Pine RMA ATR", "`strategy.yaml top_n_oi`" (shows a file name, `:154`), "ENTRY / STRONG WATCHLIST tier", "adapter". | Inferred |
| 3 | P3 | U | Good: live-intraday-only and swing-refused rules are stated up front (`:77-80`). Save errors are reported (`useGammaMove.ts` `onError`). | Inferred |

Plain wording: HOI → "the strike with the most open interest"; E2/E1 → "setup candle / breakout trigger"; tier → "signal strength (Watch, Strong watch, Entry)"; ATR → "typical daily range".
Redesign: split into "What it watches" (plain) and "Advanced (reference parameters)" (collapsed). Replace the Algo switch with the mode chip from UI-ST-01. Effort S.

---

### [UI-ST-08] Gamma Unwind board (screen)
Where: Signals dock → Gamma Unwind (`board/GammaMoveBoard.tsx`, `hooks/useGammaMove.ts`). Scores: **User 2 · Trader 2 · Developer 3**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | **P0 cand.** | T | **One click on the row "B" submits a real entry with no review or confirm step.** `GammaMoveBoard.tsx:712` `onBuy={() => { if (eligible) arm.mutate(sig.id); }}` → `useArmGammaMove` posts `/gamma-move/arm` straight away (`useGammaMove.ts`, no confirm) → `config.py:195-210` → `gamma_move_runner.arm` (returns `order_id`). The detail button does the same (`:729-733`). The test asserts that a single click calls `arm.mutate` (`GammaMoveBoard.test.tsx:257-259`, passed). Snapback has a review dialog for the same action (`useSnapback.ts` `confirm({title:'Review Snapback real entry'})`). Supertrend opens the order window. The on-board guide says "Press **B** to buy it yourself" (`StrategyGuide.tsx:49`). | Verified (test) + Inferred (order placement) |
| 2 | P2 | T | Block reasons are shown well: `gamma-entry-block-reason` and the "Entry blocked" button state (`:725-754`). The outcome appears only as a toast (`useGammaMove.ts` `notifyOrder`). | Inferred |
| 3 | P3 | U | The 'B' label is a single letter on desktop (`KiteActionButtons.tsx:10`). On a row that places a real order immediately, a single letter is too little. | Inferred |

Redesign: route Gamma through the same review dialog as Snapback: "Buy 10 RELIANCE OCT 3000 CE · ≈₹X premium · stop Y · REAL MONEY · [Place real order]". The button label names the money ("Buy · real") in the LIVE book and "Practice buy" in the SIM book. Effort S · risk low.

---

### [UI-ST-09] EMA Trend settings
Where: Connect → EMA Trend (`components/EmaTrendSettings.tsx`). Scores: **User 3 · Trader 3 · Developer 3**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P2 | U | Paper-only status is stated well here ("Paper only", "Practice trades only. No real orders.", `:82-88`). It is contradicted by the ALGO button in the mode selector (UI-ST-01 #3). | Inferred |
| 2 | P2 | U | Risk inputs take decimal fractions ("0.0025 = 0.25%", `:138`). That invites a 100× entry error. | Inferred |
| 3 | P3 | U/D | Unstyled raw `<p>` and `<button>` elements, and status text built from raw codes with `replace(/_/g,' ')` (`:93-109`). Good: optimistic-revision conflict handling (`:68,77`). | Inferred |

Redesign: percent inputs with a % suffix, blocker codes mapped to plain sentences, and the readiness block reusing the board ticket style. Effort S.

---

### [UI-ST-10] Snapback settings (+ scalp settings)
Where: Connect → Snapback (`SnapbackSettings.tsx`, `SnapbackScalpSettings.tsx`). Scores: **User 3 · Trader 3 · Developer 3**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P2 | T | Snapback has its own risk and daily-loss settings: `scalp_risk_pct` up to **5%** and `scalp_daily_loss_pct` up to **20%** (`SnapbackScalpSettings.tsx:25,30`; backend range `engines/snapback/config.py:698`), plus a typed **Capital** field up to ₹1e10 (`:24`). Nothing shows how these relate to the shared daily-loss limit or account equity, or to Supertrend's 2% cap. | Inferred |
| 2 | P3 | U | Jargon: "Ablation indicator experiments", "runner", "premium points", "VRP", "delta", "Bollinger". Two ADX controls exist: "Maximum entry ADX" and the "ADX14 trend filter" switch (`:38,99-102`). | Inferred |
| 3 | P3 | D | No test for `SnapbackScalpSettings.tsx`. The settings page itself is tested (`SnapbackSettings.test.tsx`, passed). | Verified |

Redesign: a "Limits that apply" panel that shows the binding limit across Snapback, the shared limits and the account (reuse `readiness.checks.effective_limits`, already used at `TradingModeControls.tsx:322-326`). Rename "Ablation experiments" → "Optional extra filters (testing)". Effort M.

---

### [UI-ST-11] Snapback board (screen)
Where: Signals dock → Snapback (`board/SnapbackBoard.tsx`, `hooks/useSnapback.ts:470-500`). Scores: **User 3 · Trader 3 · Developer 3**

| # | Sev | Lens | Finding / Evidence | V/I |
|---|---|---|---|---|
| 1 | P2 | U/T | The review dialog is always titled "Review Snapback real entry", and the arm call hard-codes `mode: 'LIVE'` (`useSnapback.ts` arm body). Neither checks the book being viewed. In the Simulation book the wording is wrong, or the call fails. | Inferred |
| 2 | P3 | D | A plan is **published** (POST `/snapback/plans`) before the user confirms. "Leave unarmed" leaves a published, unarmed plan behind. | Inferred |
| 3 | P3 | U | Good: block reasons are inline (`role="status"`, `:376-379`), the shared login blocker is explained, and raw codes are partly translated (`:184-186`). | Inferred |

Redesign: open the dialog before publishing (a preview endpoint), and word it by book ("Real entry · your Zerodha account" vs "Practice entry · virtual money"). Effort S/M.

---

## Jargon → plain wording (strategy screens)
ALGO/AUTO → "Trades by itself (real money)" · SIMULATION → "Practice (virtual money)" · Heikin-Ashi → smoothed candles · DTE → days to expiry · One-Red / exit counter → close when 1 of 3 lines turns red · trail/TSL → moving stop · ADX → trend strength · ATR → typical range · HOI-1 → biggest open-interest strike · E1/E2 → trigger / setup candle · tier ENTRY/WATCHLIST → "ready to buy / watching" · ablation → optional test filter · runner → let-it-run portion · R / 1R → one unit of planned loss · premium points → option price points · VRP → assumed option pricing premium · bps → hundredths of a percent.

## Not exercised
Live UI at :5180 (sign-in forbidden). Mocked Playwright screenshots. Actual click counts on device. Dark-mode contrast of the hard-coded hex colours in `TradingModeControls.tsx` (`#fdf2f2`, `#9b1c1c`, `#fff7f0`) and `TradeRulesPanels.tsx:292`.
