# Arc — repository inventory and supplementary A–Q assessments

25 November 2026. Audit only. Main b535eca9bbcfc840f6f421404b0b447d9b925552, recursive Git tree 649bbd6e71e7b2f1b897a84d4413b4ab2a0cb223; 5870 entries, truncated=false, obtained directly through GitHub Git data. Candidate refs #830 5ffff987fc56800630b7bdcfaf061f6c912d8709, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e. [Active assessments](arc-strategy-mode-aq-assessments.md) retain 17 individual records; this appendix inventories remaining source-defined families and explicit native mode axes. The tree proves path enumeration, not review of every method or deployment. Current enabled/running/signaling state, account role, effective authorization, economic status and actual UI availability at runtime are UNKNOWN for every row. Source UI capability is reported separately from deployed behavior. Preserve archived scope; do not treat these as active repair priorities or authorize them.

## 1. Source capability inventory

| Family / identifier | Source-defined mode or configuration axis | Arc source surface | Execution scope |
|---|---|---|---|
| sterling-kite / supertrend | ultra 1m; scalp 1/3/5m; intraday 5/15/30m; overnight 30/60m; swing 60m | Signals, settings, dedicated backtest, shared replay | Potential originator; current permission unknown |
| snapback | ultra 1m; scalp 1/3/5m; intraday 5/15/30m; overnight 30/60m; swing daily | Signals, settings, plans, replay | Potential originator; promotion/waiver and actual permission unknown |
| gamma_move | live_breakout or closed_5m entry trigger; base 1m/display 15m defaults; DTE-based intraday/swing classification; six historical mode scenarios | Gamma board/settings/history | Potential originator; current native live swing refused; research scenarios not live lanes |
| price_rules | manual or comparator-cross plan; partial exits 25/50/75/100; NFO/BFO NRML | Plan panel/board | Potential originator; no universal alpha |
| adaptive_edge | v1_baseline/v2_hardened; minute/3minute/5minute/15minute decision timeframes; TIME_STOP/TARGET_STOP/PROTECTION_TRAIL; LOTS/RISK_PCT | Archived opt-in, configuration, research | Verified simulation tenant + opt-in only; unified surrogate separate |
| ema_trend | swing 1D/1W; intraday 15m/60m; scalp 3m/15m; ultra 1m/5m; no overnight profile | EMA board, dedicated replay/config/plan | PAPER only for verified simulation/replay; no live origination |
| intraday | pivot_break, ma_ribbon, vwap_supertrend; configurable 1/3/5/10/15/30m; day/week pivots | Shared archived Intraday board/settings | Verified simulation tenant + opt-in only |
| opening_volume_leaders | opening-volume decision native scanner; score model sterling_opening_decision_v1; no generic horizon declaration found | Archived opt-in and dedicated endpoint | Verified simulation tenant + opt-in only |
| navigator | shadow/advisory/gate; 60m price timeframe; off/heads_up/full signal origination; spot/derivatives/both/confluence sources | Advisory/configuration/archived opt-in | Never standalone live originator; gate needs promoted calibration |
| Unified research | supertrend two-ST+EMA50; adaptive_edge V1/V2 surrogate; navigator BB/Keltner; directional; mean_reversion; EMA special dedicated path | Unified API catalog, UI subset; mode/timeframe selection | Research only, not identical to native or release lanes |
| supertrend_directional_v1 / c01_directional_delta1 | Delta-1 futures challenger, priority swing; canonical mode identities accepted by helper | Research/shadow, no confirmed separate live UI | LIVE_ORDERS_ENABLED=False; no inherited performance |
| snapback_intraday_cost_feasible_v1 | Causal premium-excursion / stressed-cost challenger | Research only | No broker authorization, distinct sample |
| NIFTY ORB Options | Historical documented 5m, 15m opening range, long CE/PE | Historical implementation docs, not identified as present standalone Arc engine | Historical; not in current release allowlist; active module/route not established |
| Syndicate standalone | 5m bar state machine, legacy manual paper terminal | Retired standalone directory, not Arc route | Local authenticated paper only, never live broker order router |
| Astro | Day/month/now forecasts and simulation, modeled ATM delta=0.5 | AstroPane / forecast and simulation UI | Advisory/model demonstration; no authority in release allowlist; economic validity unverified |
| Research workspace / KiteLake / StrategyAgent | Data capture, history, participants, replay, injected signal dispatch | Research / generic infrastructure | Not independent strategies, no origination authority inferred |

Primary inventory anchors: [backend/app/core/release_scope.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py); [backend/app/core/lane_registry.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/lane_registry.py); [backend/app/services/archived_strategies.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/archived_strategies.py); [backend/app/engines/adaptive_edge/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/adaptive_edge/config.py); [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/engines/ema_trend/manifest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/manifest.py); [backend/app/engines/intraday/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/config.py); [backend/app/engines/intraday/models.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/models.py); [backend/app/engines/navigator/schemas.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/navigator/schemas.py); [backend/app/engines/gamma_move/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/gamma_move/config.py); [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py); [frontend/src/components/kite/board/boardTypes.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/board/boardTypes.ts); [frontend/src/components/kite/replay/replayStrategies.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/replay/replayStrategies.ts); [frontend/src/components/kite/ArchivedStrategiesPanel.tsx](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/components/kite/ArchivedStrategiesPanel.tsx); [backend/app/engines/sterling_kite_engine/directional_challenger.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/sterling_kite_engine/directional_challenger.py); [backend/app/engines/snapback/challenger.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/challenger.py); [backend/app/engines/opening_volume_decision.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/opening_volume_decision.py); [docs/strategy/nifty-orb-options/IMPLEMENTATION_STATUS.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/nifty-orb-options/IMPLEMENTATION_STATUS.md); [syndicate-options-engine/operator_guard.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/syndicate-options-engine/operator_guard.py); [syndicate-options-engine/syndicate_kite_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/syndicate-options-engine/syndicate_kite_engine.py); [frontend/src/lib/astro/engine.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/lib/astro/engine.ts); [frontend/src/lib/astro/simulate.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/lib/astro/simulate.ts); [backend/app/api/v1/endpoints/research_workspace.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/research_workspace.py); [backend/app/agents/strategy_agent.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/agents/strategy_agent.py).

The exact root engine tree includes adaptive_edge, ema_trend, gamma_move, intraday, navigator, snapback, sterling_kite_engine, unified backtest, opening-volume modules and shared indicators/analytics/common/risk/instrument-contract helpers. Research root contains Snapback frozen trials/retention; adaptive-edge root contains specifications, not a separate engine. KiteLake is data infrastructure. Legacy standalone Syndicate is separately guarded. Historical ORB documentation is not proof of a current deployed service. Distinct axis combinations are not automatically supported live modes.

## 2. Supplementary A–Q individual assessments

These are source-oriented assessment records, not completed execution checks. Explicit UNKNOWNs are intentional. All Q fields also inherit the common G0–G9 contract in [acceptance spec](arc-strategy-readiness-acceptance-spec.md). Archived/research items remain separate from the user's active strategy repair priorities.

### 1. EMA Trend — swing

STRATEGY: EMA Trend  
STRATEGY ID: `ema_trend`  
MODE: swing  
LIVE / SIMULATION / ADVISORY: PAPER / replay only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Exact daily signal and weekly context bars; date-effective contract/product; no spot-index execution.

**B. SIGNAL CORRECTNESS:** Original EMA 10/21 and SuperTrend setup lifecycle; frozen rules and completed context; per-mode golden vectors not run.

**C. CONFIGURATION WORKFLOW:** Validated config, expected revision PATCH, plan config revision and idempotent arm; preserve PAPER mode.

**D. ENTRY LOGIC:** Versioned selected-instrument setup; prove next observable quote, no stale/chased entry.

**E. EXIT LOGIC:** condition-based; no fixed holding-bar cap; STOP_THEN_STRUCTURAL_THEN_QUARTERS contract; verify add-backs and flatten.

**F. BROKER EXECUTION:** Simulation/replay tenant identity required by manifest; live_eligible=False; no real broker write.

**G. RISK MANAGEMENT:** Allocation, risk_fraction <=0.005, strategy_risk_fraction <=0.0075, daily loss <=0.01, drawdown <=0.05; verify fraction/% UI round trip.

**H. BACKTEST ACCURACY:** Dedicated lifecycle report; estimated fee schedule, not broker fees; no corrected independent replay.

**I. P&L RECONCILIATION:** Per campaign partial exits/add-back/costs and marked equity; actual reconciliation unverified.

**J. OUT-OF-SAMPLE RESULTS:** Historical negative/insufficient sample recorded in master ARC-RCA-052; no verified ${m}-specific OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward sample.

**L. ECONOMIC VALIDATION:** Insufficient evidence; simulation results not profitability proof.

**M. USER EXPERIENCE:** EMA board and replay/config/plan; clearly show paper-only, selected mode, revision and fee estimates.

**N. OPEN ISSUES:** ARC-RCA-052/053, shared G0/G1/G7/G8.

**O. ROOT CAUSES:** Historical disclosure and risk-unit discrepancy; runtime cause unverified.

**P. DEPENDENCIES:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/engines/ema_trend/manifest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/manifest.py); [backend/app/api/v1/endpoints/ema_trend.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/ema_trend.py).

**Q. VERIFICATION REQUIREMENTS:** Test daily/weekly prefix invariance, exact instrument, stale revision, add-backs, condition-based; no fixed holding-bar cap, risk fractions and tenant egress.

**OPERATIONAL VERDICT:** Source capability documented; simulation correctness unverified.

**ECONOMIC VERDICT:** Insufficient authoritative evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 2. EMA Trend — intraday

STRATEGY: EMA Trend  
STRATEGY ID: `ema_trend`  
MODE: intraday  
LIVE / SIMULATION / ADVISORY: PAPER / replay only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Exact 15m signal and 60m context bars; date-effective contract/product; no spot-index execution.

**B. SIGNAL CORRECTNESS:** Original EMA 10/21 and SuperTrend setup lifecycle; frozen rules and completed context; per-mode golden vectors not run.

**C. CONFIGURATION WORKFLOW:** Validated config, expected revision PATCH, plan config revision and idempotent arm; preserve PAPER mode.

**D. ENTRY LOGIC:** Versioned selected-instrument setup; prove next observable quote, no stale/chased entry.

**E. EXIT LOGIC:** same-day force close profile; STOP_THEN_STRUCTURAL_THEN_QUARTERS contract; verify add-backs and flatten.

**F. BROKER EXECUTION:** Simulation/replay tenant identity required by manifest; live_eligible=False; no real broker write.

**G. RISK MANAGEMENT:** Allocation, risk_fraction <=0.005, strategy_risk_fraction <=0.0075, daily loss <=0.01, drawdown <=0.05; verify fraction/% UI round trip.

**H. BACKTEST ACCURACY:** Dedicated lifecycle report; estimated fee schedule, not broker fees; no corrected independent replay.

**I. P&L RECONCILIATION:** Per campaign partial exits/add-back/costs and marked equity; actual reconciliation unverified.

**J. OUT-OF-SAMPLE RESULTS:** Historical negative/insufficient sample recorded in master ARC-RCA-052; no verified ${m}-specific OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward sample.

**L. ECONOMIC VALIDATION:** Insufficient evidence; simulation results not profitability proof.

**M. USER EXPERIENCE:** EMA board and replay/config/plan; clearly show paper-only, selected mode, revision and fee estimates.

**N. OPEN ISSUES:** ARC-RCA-052/053, shared G0/G1/G7/G8.

**O. ROOT CAUSES:** Historical disclosure and risk-unit discrepancy; runtime cause unverified.

**P. DEPENDENCIES:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/engines/ema_trend/manifest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/manifest.py); [backend/app/api/v1/endpoints/ema_trend.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/ema_trend.py).

**Q. VERIFICATION REQUIREMENTS:** Test 15m/60m prefix invariance, exact instrument, stale revision, add-backs, same-day force close profile, risk fractions and tenant egress.

**OPERATIONAL VERDICT:** Source capability documented; simulation correctness unverified.

**ECONOMIC VERDICT:** Insufficient authoritative evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 3. EMA Trend — scalping

STRATEGY: EMA Trend  
STRATEGY ID: `ema_trend`  
MODE: scalping  
LIVE / SIMULATION / ADVISORY: PAPER / replay only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Exact 3m signal and 15m context bars; date-effective contract/product; no spot-index execution.

**B. SIGNAL CORRECTNESS:** Original EMA 10/21 and SuperTrend setup lifecycle; frozen rules and completed context; per-mode golden vectors not run.

**C. CONFIGURATION WORKFLOW:** Validated config, expected revision PATCH, plan config revision and idempotent arm; preserve PAPER mode.

**D. ENTRY LOGIC:** Versioned selected-instrument setup; prove next observable quote, no stale/chased entry.

**E. EXIT LOGIC:** 20-bar max hold; STOP_THEN_STRUCTURAL_THEN_QUARTERS contract; verify add-backs and flatten.

**F. BROKER EXECUTION:** Simulation/replay tenant identity required by manifest; live_eligible=False; no real broker write.

**G. RISK MANAGEMENT:** Allocation, risk_fraction <=0.005, strategy_risk_fraction <=0.0075, daily loss <=0.01, drawdown <=0.05; verify fraction/% UI round trip.

**H. BACKTEST ACCURACY:** Dedicated lifecycle report; estimated fee schedule, not broker fees; no corrected independent replay.

**I. P&L RECONCILIATION:** Per campaign partial exits/add-back/costs and marked equity; actual reconciliation unverified.

**J. OUT-OF-SAMPLE RESULTS:** Historical negative/insufficient sample recorded in master ARC-RCA-052; no verified ${m}-specific OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward sample.

**L. ECONOMIC VALIDATION:** Insufficient evidence; simulation results not profitability proof.

**M. USER EXPERIENCE:** EMA board and replay/config/plan; clearly show paper-only, selected mode, revision and fee estimates.

**N. OPEN ISSUES:** ARC-RCA-052/053, shared G0/G1/G7/G8.

**O. ROOT CAUSES:** Historical disclosure and risk-unit discrepancy; runtime cause unverified.

**P. DEPENDENCIES:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/engines/ema_trend/manifest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/manifest.py); [backend/app/api/v1/endpoints/ema_trend.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/ema_trend.py).

**Q. VERIFICATION REQUIREMENTS:** Test 3m/15m prefix invariance, exact instrument, stale revision, add-backs, 20-bar max hold, risk fractions and tenant egress.

**OPERATIONAL VERDICT:** Source capability documented; simulation correctness unverified.

**ECONOMIC VERDICT:** Insufficient authoritative evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 4. EMA Trend — ultra_scalping

STRATEGY: EMA Trend  
STRATEGY ID: `ema_trend`  
MODE: ultra_scalping  
LIVE / SIMULATION / ADVISORY: PAPER / replay only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Exact 1m signal and 5m context bars; date-effective contract/product; no spot-index execution.

**B. SIGNAL CORRECTNESS:** Original EMA 10/21 and SuperTrend setup lifecycle; frozen rules and completed context; per-mode golden vectors not run.

**C. CONFIGURATION WORKFLOW:** Validated config, expected revision PATCH, plan config revision and idempotent arm; preserve PAPER mode.

**D. ENTRY LOGIC:** Versioned selected-instrument setup; prove next observable quote, no stale/chased entry.

**E. EXIT LOGIC:** 15-bar max hold; STOP_THEN_STRUCTURAL_THEN_QUARTERS contract; verify add-backs and flatten.

**F. BROKER EXECUTION:** Simulation/replay tenant identity required by manifest; live_eligible=False; no real broker write.

**G. RISK MANAGEMENT:** Allocation, risk_fraction <=0.005, strategy_risk_fraction <=0.0075, daily loss <=0.01, drawdown <=0.05; verify fraction/% UI round trip.

**H. BACKTEST ACCURACY:** Dedicated lifecycle report; estimated fee schedule, not broker fees; no corrected independent replay.

**I. P&L RECONCILIATION:** Per campaign partial exits/add-back/costs and marked equity; actual reconciliation unverified.

**J. OUT-OF-SAMPLE RESULTS:** Historical negative/insufficient sample recorded in master ARC-RCA-052; no verified ${m}-specific OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward sample.

**L. ECONOMIC VALIDATION:** Insufficient evidence; simulation results not profitability proof.

**M. USER EXPERIENCE:** EMA board and replay/config/plan; clearly show paper-only, selected mode, revision and fee estimates.

**N. OPEN ISSUES:** ARC-RCA-052/053, shared G0/G1/G7/G8.

**O. ROOT CAUSES:** Historical disclosure and risk-unit discrepancy; runtime cause unverified.

**P. DEPENDENCIES:** [backend/app/engines/ema_trend/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/config.py); [backend/app/engines/ema_trend/manifest.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/ema_trend/manifest.py); [backend/app/api/v1/endpoints/ema_trend.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/ema_trend.py).

**Q. VERIFICATION REQUIREMENTS:** Test 1m/5m prefix invariance, exact instrument, stale revision, add-backs, 15-bar max hold, risk fractions and tenant egress.

**OPERATIONAL VERDICT:** Source capability documented; simulation correctness unverified.

**ECONOMIC VERDICT:** Insufficient authoritative evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 5. Adaptive Edge — minute native decision interval

STRATEGY: Adaptive Edge  
STRATEGY ID: `adaptive_edge`  
MODE: minute native decision interval  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; V1/V2 config axis, not live originator  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Timestamped minute bars and authentic depth/order-flow/volume/OI features; capability-aware unavailable features.

**B. SIGNAL CORRECTNESS:** Native production-semantic pipeline F101–F114 distinct from unified surrogate; v1_baseline/v2_hardened separately versioned. No exact calibration verified.

**C. CONFIGURATION WORKFLOW:** Archived opt-in plus config validation; V1/V2, stop/sizing/exit policies; verify actual effective settings.

**D. ENTRY LOGIC:** Feature maturity, predictive uncertainty, economic selection, admission; refuse missing evidence.

**E. EXIT LOGIC:** TIME_STOP/TARGET_STOP/PROTECTION_TRAIL configured; causal trigger sequencing and partial lots.

**F. BROKER EXECUTION:** Simulation-only scope; no permission restored by archive toggle; prove no real egress.

**G. RISK MANAGEMENT:** LOTS or RISK_PCT; per-mode risk/capital/fees and cost stress.

**H. BACKTEST ACCURACY:** Unified V1/V2 approximation not native parity; equal costs required; no genuine corrected replay.

**I. P&L RECONCILIATION:** Actual paper fill events, independent tranche cash/MTM, no assumed fill.

**J. OUT-OF-SAMPLE RESULTS:** Historical F102 zero directional calls in two setups; no verified interval-specific OOS.

**K. FORWARD EVIDENCE:** No verified native forward evidence.

**L. ECONOMIC VALIDATION:** Historical evidence does not support automatic promotion.

**M. USER EXPERIENCE:** Archived settings and explicit reason for unavailable features; distinguish research/live.

**N. OPEN ISSUES:** ARC-RCA-007/019/024/026/037; CV-26 volume causality relates to surrogate.

**O. ROOT CAUSES:** Data-feature availability and non-equivalent research semantics; true current edge unknown.

**P. DEPENDENCIES:** [backend/app/engines/adaptive_edge/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/adaptive_edge/config.py); [backend/app/services/adaptive_edge.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/adaptive_edge.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Test both configured versions at minute, feature as-of time, equal friction, partial/restart lifecycle and verified sim isolation.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient native predictive/economic evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 6. Adaptive Edge — 3minute native decision interval

STRATEGY: Adaptive Edge  
STRATEGY ID: `adaptive_edge`  
MODE: 3minute native decision interval  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; V1/V2 config axis, not live originator  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Timestamped 3minute bars and authentic depth/order-flow/volume/OI features; capability-aware unavailable features.

**B. SIGNAL CORRECTNESS:** Native production-semantic pipeline F101–F114 distinct from unified surrogate; v1_baseline/v2_hardened separately versioned. No exact calibration verified.

**C. CONFIGURATION WORKFLOW:** Archived opt-in plus config validation; V1/V2, stop/sizing/exit policies; verify actual effective settings.

**D. ENTRY LOGIC:** Feature maturity, predictive uncertainty, economic selection, admission; refuse missing evidence.

**E. EXIT LOGIC:** TIME_STOP/TARGET_STOP/PROTECTION_TRAIL configured; causal trigger sequencing and partial lots.

**F. BROKER EXECUTION:** Simulation-only scope; no permission restored by archive toggle; prove no real egress.

**G. RISK MANAGEMENT:** LOTS or RISK_PCT; per-mode risk/capital/fees and cost stress.

**H. BACKTEST ACCURACY:** Unified V1/V2 approximation not native parity; equal costs required; no genuine corrected replay.

**I. P&L RECONCILIATION:** Actual paper fill events, independent tranche cash/MTM, no assumed fill.

**J. OUT-OF-SAMPLE RESULTS:** Historical F102 zero directional calls in two setups; no verified interval-specific OOS.

**K. FORWARD EVIDENCE:** No verified native forward evidence.

**L. ECONOMIC VALIDATION:** Historical evidence does not support automatic promotion.

**M. USER EXPERIENCE:** Archived settings and explicit reason for unavailable features; distinguish research/live.

**N. OPEN ISSUES:** ARC-RCA-007/019/024/026/037; CV-26 volume causality relates to surrogate.

**O. ROOT CAUSES:** Data-feature availability and non-equivalent research semantics; true current edge unknown.

**P. DEPENDENCIES:** [backend/app/engines/adaptive_edge/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/adaptive_edge/config.py); [backend/app/services/adaptive_edge.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/adaptive_edge.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Test both configured versions at 3minute, feature as-of time, equal friction, partial/restart lifecycle and verified sim isolation.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient native predictive/economic evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 7. Adaptive Edge — 5minute native decision interval

STRATEGY: Adaptive Edge  
STRATEGY ID: `adaptive_edge`  
MODE: 5minute native decision interval  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; V1/V2 config axis, not live originator  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Timestamped 5minute bars and authentic depth/order-flow/volume/OI features; capability-aware unavailable features.

**B. SIGNAL CORRECTNESS:** Native production-semantic pipeline F101–F114 distinct from unified surrogate; v1_baseline/v2_hardened separately versioned. No exact calibration verified.

**C. CONFIGURATION WORKFLOW:** Archived opt-in plus config validation; V1/V2, stop/sizing/exit policies; verify actual effective settings.

**D. ENTRY LOGIC:** Feature maturity, predictive uncertainty, economic selection, admission; refuse missing evidence.

**E. EXIT LOGIC:** TIME_STOP/TARGET_STOP/PROTECTION_TRAIL configured; causal trigger sequencing and partial lots.

**F. BROKER EXECUTION:** Simulation-only scope; no permission restored by archive toggle; prove no real egress.

**G. RISK MANAGEMENT:** LOTS or RISK_PCT; per-mode risk/capital/fees and cost stress.

**H. BACKTEST ACCURACY:** Unified V1/V2 approximation not native parity; equal costs required; no genuine corrected replay.

**I. P&L RECONCILIATION:** Actual paper fill events, independent tranche cash/MTM, no assumed fill.

**J. OUT-OF-SAMPLE RESULTS:** Historical F102 zero directional calls in two setups; no verified interval-specific OOS.

**K. FORWARD EVIDENCE:** No verified native forward evidence.

**L. ECONOMIC VALIDATION:** Historical evidence does not support automatic promotion.

**M. USER EXPERIENCE:** Archived settings and explicit reason for unavailable features; distinguish research/live.

**N. OPEN ISSUES:** ARC-RCA-007/019/024/026/037; CV-26 volume causality relates to surrogate.

**O. ROOT CAUSES:** Data-feature availability and non-equivalent research semantics; true current edge unknown.

**P. DEPENDENCIES:** [backend/app/engines/adaptive_edge/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/adaptive_edge/config.py); [backend/app/services/adaptive_edge.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/adaptive_edge.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Test both configured versions at 5minute, feature as-of time, equal friction, partial/restart lifecycle and verified sim isolation.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient native predictive/economic evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 8. Adaptive Edge — 15minute native decision interval

STRATEGY: Adaptive Edge  
STRATEGY ID: `adaptive_edge`  
MODE: 15minute native decision interval  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; V1/V2 config axis, not live originator  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Timestamped 15minute bars and authentic depth/order-flow/volume/OI features; capability-aware unavailable features.

**B. SIGNAL CORRECTNESS:** Native production-semantic pipeline F101–F114 distinct from unified surrogate; v1_baseline/v2_hardened separately versioned. No exact calibration verified.

**C. CONFIGURATION WORKFLOW:** Archived opt-in plus config validation; V1/V2, stop/sizing/exit policies; verify actual effective settings.

**D. ENTRY LOGIC:** Feature maturity, predictive uncertainty, economic selection, admission; refuse missing evidence.

**E. EXIT LOGIC:** TIME_STOP/TARGET_STOP/PROTECTION_TRAIL configured; causal trigger sequencing and partial lots.

**F. BROKER EXECUTION:** Simulation-only scope; no permission restored by archive toggle; prove no real egress.

**G. RISK MANAGEMENT:** LOTS or RISK_PCT; per-mode risk/capital/fees and cost stress.

**H. BACKTEST ACCURACY:** Unified V1/V2 approximation not native parity; equal costs required; no genuine corrected replay.

**I. P&L RECONCILIATION:** Actual paper fill events, independent tranche cash/MTM, no assumed fill.

**J. OUT-OF-SAMPLE RESULTS:** Historical F102 zero directional calls in two setups; no verified interval-specific OOS.

**K. FORWARD EVIDENCE:** No verified native forward evidence.

**L. ECONOMIC VALIDATION:** Historical evidence does not support automatic promotion.

**M. USER EXPERIENCE:** Archived settings and explicit reason for unavailable features; distinguish research/live.

**N. OPEN ISSUES:** ARC-RCA-007/019/024/026/037; CV-26 volume causality relates to surrogate.

**O. ROOT CAUSES:** Data-feature availability and non-equivalent research semantics; true current edge unknown.

**P. DEPENDENCIES:** [backend/app/engines/adaptive_edge/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/adaptive_edge/config.py); [backend/app/services/adaptive_edge.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/adaptive_edge.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Test both configured versions at 15minute, feature as-of time, equal friction, partial/restart lifecycle and verified sim isolation.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient native predictive/economic evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 9. Intraday Pack — Pivot Break — intraday; 1/3/5/10/15/30m configurable

STRATEGY: Intraday Pack  
STRATEGY ID: `pivot_break`  
MODE: Pivot Break — intraday; 1/3/5/10/15/30m configurable  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; parent intraday  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Completed exact session OHLCV; 1/3/5/10/15/30m configured; authentic volume especially VWAP.

**B. SIGNAL CORRECTNESS:** day/week pivot structure and breakout confirmation; inspect exact evaluator settings, warmup and signal keys; no full golden-vector proof.

**C. CONFIGURATION WORKFLOW:** Shared pack config and strategy selection; pivot day/week, source/trail/sizing modes; per-strategy toggle/readback.

**D. ENTRY LOGIC:** Same-day eligible option contract and timing; no implication of independent live mode.

**E. EXIT LOGIC:** Same-day closure, stop source VWAP/ST/wider, trail none/breakeven/atr/structure; gap and partial proof.

**F. BROKER EXECUTION:** Archived sim only; preserve owned legacy exit management; no live origination.

**G. RISK MANAGEMENT:** Risk/lot sizing, actual quote depth, fees, account MTM and session limits.

**H. BACKTEST ACCURACY:** Dedicated intraday backtest and walkforward modules; exact date/interval/cost evidence not rerun.

**I. P&L RECONCILIATION:** Separate per-evaluator trades and shared portfolio capital; marked vs realized evidence.

**J. OUT-OF-SAMPLE RESULTS:** No verified current independent OOS by evaluator/interval.

**K. FORWARD EVIDENCE:** No authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Unknown; do not infer edge from board.

**M. USER EXPERIENCE:** One shared Intraday board, strategy ID distinct; archived disabled state and explicit refusal.

**N. OPEN ISSUES:** ARC-RCA-010/012/019/037/059.

**O. ROOT CAUSES:** Capability and actual source/economic parity unverified.

**P. DEPENDENCIES:** [backend/app/engines/intraday/strategies.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/strategies.py); [backend/app/engines/intraday/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/config.py); [backend/app/engines/intraday/models.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/models.py).

**Q. VERIFICATION REQUIREMENTS:** Run every supported interval for this evaluator independently; day/week pivots, stop modes, no cross-session carry, sim egress and parity.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 10. Intraday Pack — MA Ribbon — intraday; 1/3/5/10/15/30m configurable

STRATEGY: Intraday Pack  
STRATEGY ID: `ma_ribbon`  
MODE: MA Ribbon — intraday; 1/3/5/10/15/30m configurable  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; parent intraday  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Completed exact session OHLCV; 1/3/5/10/15/30m configured; authentic volume especially VWAP.

**B. SIGNAL CORRECTNESS:** moving-average ribbon alignment and reversal; inspect exact evaluator settings, warmup and signal keys; no full golden-vector proof.

**C. CONFIGURATION WORKFLOW:** Shared pack config and strategy selection; pivot day/week, source/trail/sizing modes; per-strategy toggle/readback.

**D. ENTRY LOGIC:** Same-day eligible option contract and timing; no implication of independent live mode.

**E. EXIT LOGIC:** Same-day closure, stop source VWAP/ST/wider, trail none/breakeven/atr/structure; gap and partial proof.

**F. BROKER EXECUTION:** Archived sim only; preserve owned legacy exit management; no live origination.

**G. RISK MANAGEMENT:** Risk/lot sizing, actual quote depth, fees, account MTM and session limits.

**H. BACKTEST ACCURACY:** Dedicated intraday backtest and walkforward modules; exact date/interval/cost evidence not rerun.

**I. P&L RECONCILIATION:** Separate per-evaluator trades and shared portfolio capital; marked vs realized evidence.

**J. OUT-OF-SAMPLE RESULTS:** No verified current independent OOS by evaluator/interval.

**K. FORWARD EVIDENCE:** No authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Unknown; do not infer edge from board.

**M. USER EXPERIENCE:** One shared Intraday board, strategy ID distinct; archived disabled state and explicit refusal.

**N. OPEN ISSUES:** ARC-RCA-010/012/019/037/059.

**O. ROOT CAUSES:** Capability and actual source/economic parity unverified.

**P. DEPENDENCIES:** [backend/app/engines/intraday/strategies.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/strategies.py); [backend/app/engines/intraday/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/config.py); [backend/app/engines/intraday/models.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/models.py).

**Q. VERIFICATION REQUIREMENTS:** Run every supported interval for this evaluator independently; day/week pivots, stop modes, no cross-session carry, sim egress and parity.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 11. Intraday Pack — VWAP SuperTrend — intraday; 1/3/5/10/15/30m configurable

STRATEGY: Intraday Pack  
STRATEGY ID: `vwap_supertrend`  
MODE: VWAP SuperTrend — intraday; 1/3/5/10/15/30m configurable  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in; parent intraday  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Completed exact session OHLCV; 1/3/5/10/15/30m configured; authentic volume especially VWAP.

**B. SIGNAL CORRECTNESS:** VWAP and SuperTrend alignment; inspect exact evaluator settings, warmup and signal keys; no full golden-vector proof.

**C. CONFIGURATION WORKFLOW:** Shared pack config and strategy selection; pivot day/week, source/trail/sizing modes; per-strategy toggle/readback.

**D. ENTRY LOGIC:** Same-day eligible option contract and timing; no implication of independent live mode.

**E. EXIT LOGIC:** Same-day closure, stop source VWAP/ST/wider, trail none/breakeven/atr/structure; gap and partial proof.

**F. BROKER EXECUTION:** Archived sim only; preserve owned legacy exit management; no live origination.

**G. RISK MANAGEMENT:** Risk/lot sizing, actual quote depth, fees, account MTM and session limits.

**H. BACKTEST ACCURACY:** Dedicated intraday backtest and walkforward modules; exact date/interval/cost evidence not rerun.

**I. P&L RECONCILIATION:** Separate per-evaluator trades and shared portfolio capital; marked vs realized evidence.

**J. OUT-OF-SAMPLE RESULTS:** No verified current independent OOS by evaluator/interval.

**K. FORWARD EVIDENCE:** No authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Unknown; do not infer edge from board.

**M. USER EXPERIENCE:** One shared Intraday board, strategy ID distinct; archived disabled state and explicit refusal.

**N. OPEN ISSUES:** ARC-RCA-010/012/019/037/059.

**O. ROOT CAUSES:** Capability and actual source/economic parity unverified.

**P. DEPENDENCIES:** [backend/app/engines/intraday/strategies.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/strategies.py); [backend/app/engines/intraday/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/config.py); [backend/app/engines/intraday/models.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/intraday/models.py).

**Q. VERIFICATION REQUIREMENTS:** Run every supported interval for this evaluator independently; day/week pivots, stop modes, no cross-session carry, sim egress and parity.

**OPERATIONAL VERDICT:** Unverified archived simulation capability.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 12. Navigator — shadow — 60m price series

STRATEGY: Navigator  
STRATEGY ID: `navigator`  
MODE: shadow — 60m price series  
LIVE / SIMULATION / ADVISORY: Advisory/context only, no standalone live orders  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Completed 60m price bars plus authentic AVWAP, flow, gamma, volatility evidence; missing components typed.

**B. SIGNAL CORRECTNESS:** Fusion of base signals and context; unified BB/Keltner breakout is not native equivalence.

**C. CONFIGURATION WORKFLOW:** Revisioned config; operating_mode, signal_origination, source/scope and calibration revision; gate needs promoted report.

**D. ENTRY LOGIC:** Context/observations only; no standalone entry.

**E. EXIT LOGIC:** Underlying owned strategy determines exit; Navigator not owner of standalone positions.

**F. BROKER EXECUTION:** Release scope excludes standalone orders; no simulated trade claim from advisory signal.

**G. RISK MANAGEMENT:** Context must not bypass underlying strategy risk; unavailable evidence policy explicit.

**H. BACKTEST ACCURACY:** Unified surrogate separate; compare exact component features and as-of joins.

**I. P&L RECONCILIATION:** No native standalone fill ledger inferred; attribute decisions separately.

**J. OUT-OF-SAMPLE RESULTS:** No verified current OOS for this mode.

**K. FORWARD EVIDENCE:** No authoritative independent fills.

**L. ECONOMIC VALIDATION:** Unknown calibrated contribution.

**M. USER EXPERIENCE:** Navigator advisory board/config; gate readiness and explicit degraded component status.

**N. OPEN ISSUES:** ARC-RCA-007/010/041/042/058.

**O. ROOT CAUSES:** Non-equivalent surrogate and calibration evidence unknown.

**P. DEPENDENCIES:** [backend/app/engines/navigator/schemas.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/navigator/schemas.py); [backend/app/api/v1/endpoints/navigator.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/navigator.py); [backend/app/services/navigator/config_store.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/navigator/config_store.py).

**Q. VERIFICATION REQUIREMENTS:** Verify shadow transition with revision and promoted-report conditions, no standalone orders, exact source timestamps and base-strategy attribution.

**OPERATIONAL VERDICT:** Source mode documented; actual effects unverified.

**ECONOMIC VERDICT:** No verified standalone economic edge.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 13. Navigator — advisory — 60m price series

STRATEGY: Navigator  
STRATEGY ID: `navigator`  
MODE: advisory — 60m price series  
LIVE / SIMULATION / ADVISORY: Advisory/context only, no standalone live orders  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Completed 60m price bars plus authentic AVWAP, flow, gamma, volatility evidence; missing components typed.

**B. SIGNAL CORRECTNESS:** Fusion of base signals and context; unified BB/Keltner breakout is not native equivalence.

**C. CONFIGURATION WORKFLOW:** Revisioned config; operating_mode, signal_origination, source/scope and calibration revision; gate needs promoted report.

**D. ENTRY LOGIC:** Context/observations only; no standalone entry.

**E. EXIT LOGIC:** Underlying owned strategy determines exit; Navigator not owner of standalone positions.

**F. BROKER EXECUTION:** Release scope excludes standalone orders; no simulated trade claim from advisory signal.

**G. RISK MANAGEMENT:** Context must not bypass underlying strategy risk; unavailable evidence policy explicit.

**H. BACKTEST ACCURACY:** Unified surrogate separate; compare exact component features and as-of joins.

**I. P&L RECONCILIATION:** No native standalone fill ledger inferred; attribute decisions separately.

**J. OUT-OF-SAMPLE RESULTS:** No verified current OOS for this mode.

**K. FORWARD EVIDENCE:** No authoritative independent fills.

**L. ECONOMIC VALIDATION:** Unknown calibrated contribution.

**M. USER EXPERIENCE:** Navigator advisory board/config; gate readiness and explicit degraded component status.

**N. OPEN ISSUES:** ARC-RCA-007/010/041/042/058.

**O. ROOT CAUSES:** Non-equivalent surrogate and calibration evidence unknown.

**P. DEPENDENCIES:** [backend/app/engines/navigator/schemas.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/navigator/schemas.py); [backend/app/api/v1/endpoints/navigator.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/navigator.py); [backend/app/services/navigator/config_store.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/navigator/config_store.py).

**Q. VERIFICATION REQUIREMENTS:** Verify advisory transition with revision and promoted-report conditions, no standalone orders, exact source timestamps and base-strategy attribution.

**OPERATIONAL VERDICT:** Source mode documented; actual effects unverified.

**ECONOMIC VERDICT:** No verified standalone economic edge.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 14. Navigator — gate — 60m price series

STRATEGY: Navigator  
STRATEGY ID: `navigator`  
MODE: gate — 60m price series  
LIVE / SIMULATION / ADVISORY: Advisory/context only, no standalone live orders  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Completed 60m price bars plus authentic AVWAP, flow, gamma, volatility evidence; missing components typed.

**B. SIGNAL CORRECTNESS:** Fusion of base signals and context; unified BB/Keltner breakout is not native equivalence.

**C. CONFIGURATION WORKFLOW:** Revisioned config; operating_mode, signal_origination, source/scope and calibration revision; gate needs promoted report.

**D. ENTRY LOGIC:** May gate another strategy's eligible decision under promoted calibration; cannot originate alone.

**E. EXIT LOGIC:** Underlying owned strategy determines exit; Navigator not owner of standalone positions.

**F. BROKER EXECUTION:** Release scope excludes standalone orders; no simulated trade claim from advisory signal.

**G. RISK MANAGEMENT:** Context must not bypass underlying strategy risk; unavailable evidence policy explicit.

**H. BACKTEST ACCURACY:** Unified surrogate separate; compare exact component features and as-of joins.

**I. P&L RECONCILIATION:** No native standalone fill ledger inferred; attribute decisions separately.

**J. OUT-OF-SAMPLE RESULTS:** No verified current OOS for this mode.

**K. FORWARD EVIDENCE:** No authoritative independent fills.

**L. ECONOMIC VALIDATION:** Unknown calibrated contribution.

**M. USER EXPERIENCE:** Navigator advisory board/config; gate readiness and explicit degraded component status.

**N. OPEN ISSUES:** ARC-RCA-007/010/041/042/058.

**O. ROOT CAUSES:** Non-equivalent surrogate and calibration evidence unknown.

**P. DEPENDENCIES:** [backend/app/engines/navigator/schemas.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/navigator/schemas.py); [backend/app/api/v1/endpoints/navigator.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/api/v1/endpoints/navigator.py); [backend/app/services/navigator/config_store.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/navigator/config_store.py).

**Q. VERIFICATION REQUIREMENTS:** Verify gate transition with revision and promoted-report conditions, no standalone orders, exact source timestamps and base-strategy attribution.

**OPERATIONAL VERDICT:** Source mode documented; actual effects unverified.

**ECONOMIC VERDICT:** No verified standalone economic edge.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 15. Opening Volume Leaders — native opening-session scanner

STRATEGY: Opening Volume Leaders  
STRATEGY ID: `opening_volume_leaders`  
MODE: native opening-session scanner  
LIVE / SIMULATION / ADVISORY: Archived verified simulation + opt-in  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Authentic opening/session volume, candles, liquidity, breadth and option quotes.

**B. SIGNAL CORRECTNESS:** sterling_opening_decision_v1 weighted model; unknown evidence earns zero, not calibrated probability; private ORION weights not asserted.

**C. CONFIGURATION WORKFLOW:** Archive opt-in and owned OpeningExecutionConfig; no separate canonical five-mode declaration.

**D. ENTRY LOGIC:** Opening range and score/liquidity filters; no unattended live entry.

**E. EXIT LOGIC:** Owned simulated protective and exit lifecycle; partial/unknown handling unverified.

**F. BROKER EXECUTION:** Simulation only by release_scope; existing risk management retained.

**G. RISK MANAGEMENT:** Quote/spread, risk, capital, lot and daily loss; no real egress.

**H. BACKTEST ACCURACY:** No corrected historical scanner/entry replay verified.

**I. P&L RECONCILIATION:** Separate signal score from actual modeled/filled net P&L.

**J. OUT-OF-SAMPLE RESULTS:** No current independent OOS verified.

**K. FORWARD EVIDENCE:** No authoritative forward sample.

**L. ECONOMIC VALIDATION:** Unknown; score is not evidence of positive expectancy.

**M. USER EXPERIENCE:** Archived settings/dedicated opening-volume endpoint; truthful evidence completeness and refusals.

**N. OPEN ISSUES:** ARC-RCA-010/012/019/042/059.

**O. ROOT CAUSES:** Unknown authentic volume and economic validation; not asserted as live defect.

**P. DEPENDENCIES:** [backend/app/engines/opening_volume_decision.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/opening_volume_decision.py); [backend/app/services/opening_volume_execution.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/opening_volume_execution.py); [backend/app/services/archived_strategies.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/services/archived_strategies.py).

**Q. VERIFICATION REQUIREMENTS:** Validate opening session boundary, missing components, deterministic weighted score, exact broker-like simulation and archive permission.

**OPERATIONAL VERDICT:** Unverified archived simulation.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 16. Unified research — two-ST + EMA50; provider intervals 1/3/5/15/30/60m, Kite day where supported

STRATEGY: Unified research  
STRATEGY ID: `supertrend`  
MODE: two-ST + EMA50; provider intervals 1/3/5/15/30/60m, Kite day where supported  
LIVE / SIMULATION / ADVISORY: Research-only surrogate; not native strategy permission  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `f8ef31de48c10d2f143691eeb96d9bb4c672e219`, no full runtime verification.

**A. DATA QUALITY:** Candidate #830 rejects missing/invalid history and unsupported scope; verify exact dated instrument/vehicle, TrueData alias, formed-bar and requested-window evidence.

**B. SIGNAL CORRECTNESS:** fast ST flip, slow alignment and EMA50; independent native equivalence not established. CV-26 prefix issue reproduced in directional branch; shared global volume branch affects adaptive surrogate review.

**C. CONFIGURATION WORKFLOW:** Unified schema has strategy_params and provider/timeframe; no generic arbitrary strategy builder established; frozen version required.

**D. ENTRY LOGIC:** Model next eligible open, explicit lots/capital; no live submission.

**E. EXIT LOGIC:** Model stop/target/trail and terminal handling; require ordered event assumptions, disclose uncertainty.

**F. BROKER EXECUTION:** No live broker originator; OHLC simulation only.

**G. RISK MANAGEMENT:** Candidate unlevered notional/premium reservation, not observed futures margin; fee/tail/gap and risk policy unverified.

**H. BACKTEST ACCURACY:** Candidate accounting corrections plus unresolved volume prefix, terminal and statistical caveats; no corrected replay.

**I. P&L RECONCILIATION:** Marked equity and modeled closure separated from authoritative broker P&L; verify fee/date/position ledger.

**J. OUT-OF-SAMPLE RESULTS:** No corrected independent OOS verified for this surrogate.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown after corrected causal model; not production signal performance.

**M. USER EXPERIENCE:** Truthful catalog, capability and provider badge; API/UI subset discrepancy remains review.

**N. OPEN ISSUES:** ARC-RCA-001–009/013/015–024/056/057; CV-26/27.

**O. ROOT CAUSES:** Shared provider identity, non-equivalent math and full-tape feature selection; no runtime claim.

**P. DEPENDENCIES:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Frozen exact provider/instrument/timeframe; prefix invariance at zero-to-positive volume; equal costs, exact chronology and explicit unsupported intervals.

**OPERATIONAL VERDICT:** Research implementation not fully verified.

**ECONOMIC VERDICT:** No corrected economic verdict.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 17. Unified research — v1_baseline; provider intervals 1/3/5/15/30/60m, Kite day where supported

STRATEGY: Unified research  
STRATEGY ID: `adaptive_edge`  
MODE: v1_baseline; provider intervals 1/3/5/15/30/60m, Kite day where supported  
LIVE / SIMULATION / ADVISORY: Research-only surrogate; not native strategy permission  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `f8ef31de48c10d2f143691eeb96d9bb4c672e219`, no full runtime verification.

**A. DATA QUALITY:** Candidate #830 rejects missing/invalid history and unsupported scope; verify exact dated instrument/vehicle, TrueData alias, formed-bar and requested-window evidence.

**B. SIGNAL CORRECTNESS:** rolling range breakout, daily VWAP/EMA20 and volume or ATR expansion; independent native equivalence not established. CV-26 prefix issue reproduced in directional branch; shared global volume branch affects adaptive surrogate review.

**C. CONFIGURATION WORKFLOW:** Unified schema has strategy_params and provider/timeframe; no generic arbitrary strategy builder established; frozen version required.

**D. ENTRY LOGIC:** Model next eligible open, explicit lots/capital; no live submission.

**E. EXIT LOGIC:** Model stop/target/trail and terminal handling; require ordered event assumptions, disclose uncertainty.

**F. BROKER EXECUTION:** No live broker originator; OHLC simulation only.

**G. RISK MANAGEMENT:** Candidate unlevered notional/premium reservation, not observed futures margin; fee/tail/gap and risk policy unverified.

**H. BACKTEST ACCURACY:** Candidate accounting corrections plus unresolved volume prefix, terminal and statistical caveats; no corrected replay.

**I. P&L RECONCILIATION:** Marked equity and modeled closure separated from authoritative broker P&L; verify fee/date/position ledger.

**J. OUT-OF-SAMPLE RESULTS:** No corrected independent OOS verified for this surrogate.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown after corrected causal model; not production signal performance.

**M. USER EXPERIENCE:** Truthful catalog, capability and provider badge; API/UI subset discrepancy remains review.

**N. OPEN ISSUES:** ARC-RCA-001–009/013/015–024/056/057; CV-26/27.

**O. ROOT CAUSES:** Shared provider identity, non-equivalent math and full-tape feature selection; no runtime claim.

**P. DEPENDENCIES:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Frozen exact provider/instrument/timeframe; prefix invariance at zero-to-positive volume; equal costs, exact chronology and explicit unsupported intervals.

**OPERATIONAL VERDICT:** Research implementation not fully verified.

**ECONOMIC VERDICT:** No corrected economic verdict.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 18. Unified research — v2_hardened; provider intervals 1/3/5/15/30/60m, Kite day where supported

STRATEGY: Unified research  
STRATEGY ID: `adaptive_edge`  
MODE: v2_hardened; provider intervals 1/3/5/15/30/60m, Kite day where supported  
LIVE / SIMULATION / ADVISORY: Research-only surrogate; not native strategy permission  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `f8ef31de48c10d2f143691eeb96d9bb4c672e219`, no full runtime verification.

**A. DATA QUALITY:** Candidate #830 rejects missing/invalid history and unsupported scope; verify exact dated instrument/vehicle, TrueData alias, formed-bar and requested-window evidence.

**B. SIGNAL CORRECTNESS:** V1 approximation plus body filter and opening lockout; independent native equivalence not established. CV-26 prefix issue reproduced in directional branch; shared global volume branch affects adaptive surrogate review.

**C. CONFIGURATION WORKFLOW:** Unified schema has strategy_params and provider/timeframe; no generic arbitrary strategy builder established; frozen version required.

**D. ENTRY LOGIC:** Model next eligible open, explicit lots/capital; no live submission.

**E. EXIT LOGIC:** Model stop/target/trail and terminal handling; require ordered event assumptions, disclose uncertainty.

**F. BROKER EXECUTION:** No live broker originator; OHLC simulation only.

**G. RISK MANAGEMENT:** Candidate unlevered notional/premium reservation, not observed futures margin; fee/tail/gap and risk policy unverified.

**H. BACKTEST ACCURACY:** Candidate accounting corrections plus unresolved volume prefix, terminal and statistical caveats; no corrected replay.

**I. P&L RECONCILIATION:** Marked equity and modeled closure separated from authoritative broker P&L; verify fee/date/position ledger.

**J. OUT-OF-SAMPLE RESULTS:** No corrected independent OOS verified for this surrogate.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown after corrected causal model; not production signal performance.

**M. USER EXPERIENCE:** Truthful catalog, capability and provider badge; API/UI subset discrepancy remains review.

**N. OPEN ISSUES:** ARC-RCA-001–009/013/015–024/056/057; CV-26/27.

**O. ROOT CAUSES:** Shared provider identity, non-equivalent math and full-tape feature selection; no runtime claim.

**P. DEPENDENCIES:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Frozen exact provider/instrument/timeframe; prefix invariance at zero-to-positive volume; equal costs, exact chronology and explicit unsupported intervals.

**OPERATIONAL VERDICT:** Research implementation not fully verified.

**ECONOMIC VERDICT:** No corrected economic verdict.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 19. Unified research — unified surrogate; provider intervals 1/3/5/15/30/60m, Kite day where supported

STRATEGY: Unified research  
STRATEGY ID: `navigator`  
MODE: unified surrogate; provider intervals 1/3/5/15/30/60m, Kite day where supported  
LIVE / SIMULATION / ADVISORY: Research-only surrogate; not native strategy permission  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `f8ef31de48c10d2f143691eeb96d9bb4c672e219`, no full runtime verification.

**A. DATA QUALITY:** Candidate #830 rejects missing/invalid history and unsupported scope; verify exact dated instrument/vehicle, TrueData alias, formed-bar and requested-window evidence.

**B. SIGNAL CORRECTNESS:** Bollinger outside Keltner release; independent native equivalence not established. CV-26 prefix issue reproduced in directional branch; shared global volume branch affects adaptive surrogate review.

**C. CONFIGURATION WORKFLOW:** Unified schema has strategy_params and provider/timeframe; no generic arbitrary strategy builder established; frozen version required.

**D. ENTRY LOGIC:** Model next eligible open, explicit lots/capital; no live submission.

**E. EXIT LOGIC:** Model stop/target/trail and terminal handling; require ordered event assumptions, disclose uncertainty.

**F. BROKER EXECUTION:** No live broker originator; OHLC simulation only.

**G. RISK MANAGEMENT:** Candidate unlevered notional/premium reservation, not observed futures margin; fee/tail/gap and risk policy unverified.

**H. BACKTEST ACCURACY:** Candidate accounting corrections plus unresolved volume prefix, terminal and statistical caveats; no corrected replay.

**I. P&L RECONCILIATION:** Marked equity and modeled closure separated from authoritative broker P&L; verify fee/date/position ledger.

**J. OUT-OF-SAMPLE RESULTS:** No corrected independent OOS verified for this surrogate.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown after corrected causal model; not production signal performance.

**M. USER EXPERIENCE:** Truthful catalog, capability and provider badge; API/UI subset discrepancy remains review.

**N. OPEN ISSUES:** ARC-RCA-001–009/013/015–024/056/057; CV-26/27.

**O. ROOT CAUSES:** Shared provider identity, non-equivalent math and full-tape feature selection; no runtime claim.

**P. DEPENDENCIES:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Frozen exact provider/instrument/timeframe; prefix invariance at zero-to-positive volume; equal costs, exact chronology and explicit unsupported intervals.

**OPERATIONAL VERDICT:** Research implementation not fully verified.

**ECONOMIC VERDICT:** No corrected economic verdict.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 20. Unified research — unified momentum; provider intervals 1/3/5/15/30/60m, Kite day where supported

STRATEGY: Unified research  
STRATEGY ID: `directional`  
MODE: unified momentum; provider intervals 1/3/5/15/30/60m, Kite day where supported  
LIVE / SIMULATION / ADVISORY: Research-only surrogate; not native strategy permission  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `f8ef31de48c10d2f143691eeb96d9bb4c672e219`, no full runtime verification.

**A. DATA QUALITY:** Candidate #830 rejects missing/invalid history and unsupported scope; verify exact dated instrument/vehicle, TrueData alias, formed-bar and requested-window evidence.

**B. SIGNAL CORRECTNESS:** prior 20-bar breakout with volume surge or range expansion; independent native equivalence not established. CV-26 prefix issue reproduced in directional branch; shared global volume branch affects adaptive surrogate review.

**C. CONFIGURATION WORKFLOW:** Unified schema has strategy_params and provider/timeframe; no generic arbitrary strategy builder established; frozen version required.

**D. ENTRY LOGIC:** Model next eligible open, explicit lots/capital; no live submission.

**E. EXIT LOGIC:** Model stop/target/trail and terminal handling; require ordered event assumptions, disclose uncertainty.

**F. BROKER EXECUTION:** No live broker originator; OHLC simulation only.

**G. RISK MANAGEMENT:** Candidate unlevered notional/premium reservation, not observed futures margin; fee/tail/gap and risk policy unverified.

**H. BACKTEST ACCURACY:** Candidate accounting corrections plus unresolved volume prefix, terminal and statistical caveats; no corrected replay.

**I. P&L RECONCILIATION:** Marked equity and modeled closure separated from authoritative broker P&L; verify fee/date/position ledger.

**J. OUT-OF-SAMPLE RESULTS:** No corrected independent OOS verified for this surrogate.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown after corrected causal model; not production signal performance.

**M. USER EXPERIENCE:** Truthful catalog, capability and provider badge; API/UI subset discrepancy remains review.

**N. OPEN ISSUES:** ARC-RCA-001–009/013/015–024/056/057; CV-26/27.

**O. ROOT CAUSES:** Shared provider identity, non-equivalent math and full-tape feature selection; no runtime claim.

**P. DEPENDENCIES:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Frozen exact provider/instrument/timeframe; prefix invariance at zero-to-positive volume; equal costs, exact chronology and explicit unsupported intervals.

**OPERATIONAL VERDICT:** Research implementation not fully verified.

**ECONOMIC VERDICT:** No corrected economic verdict.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 21. Unified research — unified RSI/BB; provider intervals 1/3/5/15/30/60m, Kite day where supported

STRATEGY: Unified research  
STRATEGY ID: `mean_reversion`  
MODE: unified RSI/BB; provider intervals 1/3/5/15/30/60m, Kite day where supported  
LIVE / SIMULATION / ADVISORY: Research-only surrogate; not native strategy permission  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `f8ef31de48c10d2f143691eeb96d9bb4c672e219`, no full runtime verification.

**A. DATA QUALITY:** Candidate #830 rejects missing/invalid history and unsupported scope; verify exact dated instrument/vehicle, TrueData alias, formed-bar and requested-window evidence.

**B. SIGNAL CORRECTNESS:** BB touch, RSI <35/>65 and direction of RSI change (not verified divergence); independent native equivalence not established. CV-26 prefix issue reproduced in directional branch; shared global volume branch affects adaptive surrogate review.

**C. CONFIGURATION WORKFLOW:** Unified schema has strategy_params and provider/timeframe; no generic arbitrary strategy builder established; frozen version required.

**D. ENTRY LOGIC:** Model next eligible open, explicit lots/capital; no live submission.

**E. EXIT LOGIC:** Model stop/target/trail and terminal handling; require ordered event assumptions, disclose uncertainty.

**F. BROKER EXECUTION:** No live broker originator; OHLC simulation only.

**G. RISK MANAGEMENT:** Candidate unlevered notional/premium reservation, not observed futures margin; fee/tail/gap and risk policy unverified.

**H. BACKTEST ACCURACY:** Candidate accounting corrections plus unresolved volume prefix, terminal and statistical caveats; no corrected replay.

**I. P&L RECONCILIATION:** Marked equity and modeled closure separated from authoritative broker P&L; verify fee/date/position ledger.

**J. OUT-OF-SAMPLE RESULTS:** No corrected independent OOS verified for this surrogate.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown after corrected causal model; not production signal performance.

**M. USER EXPERIENCE:** Truthful catalog, capability and provider badge; API/UI subset discrepancy remains review.

**N. OPEN ISSUES:** ARC-RCA-001–009/013/015–024/056/057; CV-26/27.

**O. ROOT CAUSES:** Shared provider identity, non-equivalent math and full-tape feature selection; no runtime claim.

**P. DEPENDENCIES:** [backend/app/api/v1/endpoints/backtest.py](https://github.com/nageshmadaram/sterling/blob/5ffff987fc56800630b7bdcfaf061f6c912d8709/backend/app/api/v1/endpoints/backtest.py); [backend/app/engines/backtest/unified_engine.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/engines/backtest/unified_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Frozen exact provider/instrument/timeframe; prefix invariance at zero-to-positive volume; equal costs, exact chronology and explicit unsupported intervals.

**OPERATIONAL VERDICT:** Research implementation not fully verified.

**ECONOMIC VERDICT:** No corrected economic verdict.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 22. SuperTrend delta-1 challenger — priority swing; canonical identity helper accepts all five horizons

STRATEGY: SuperTrend delta-1 challenger  
STRATEGY ID: `supertrend_directional_v1`  
MODE: priority swing; canonical identity helper accepts all five horizons  
LIVE / SIMULATION / ADVISORY: Shadow/research only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Exact genuine contract, timestamp and costs; prior-window evidence only.

**B. SIGNAL CORRECTNESS:** same triple-ST core, delta-1 futures vehicle, separate Track C identity and near-month roll policy. Distinct identity; no baseline results inherited.

**C. CONFIGURATION WORKFLOW:** Frozen challenger version and configuration; no live activation route proven.

**D. ENTRY LOGIC:** Shadow intent or research gate, never authorize actual orders.

**E. EXIT LOGIC:** Model-specific exit and costs, no verified broker fill.

**F. BROKER EXECUTION:** Code/docs explicitly disable live orders.

**G. RISK MANAGEMENT:** Futures margin/roll or premium roundtrip stressed costs; verify funding without invented leverage.

**H. BACKTEST ACCURACY:** Predeclared research trial, no corrected independent results verified.

**I. P&L RECONCILIATION:** Separate challenger ledger; modeled upper bound not fillable target.

**J. OUT-OF-SAMPLE RESULTS:** No verified current independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward sample.

**L. ECONOMIC VALIDATION:** Unknown.

**M. USER EXPERIENCE:** Explicit shadow/research label; current UI integration unknown.

**N. OPEN ISSUES:** ARC-RCA-007/013/025/027/056/058/059.

**O. ROOT CAUSES:** Vehicle/economic feasibility research, not proven live defect.

**P. DEPENDENCIES:** [backend/app/engines/sterling_kite_engine/directional_challenger.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/sterling_kite_engine/directional_challenger.py).

**Q. VERIFICATION REQUIREMENTS:** Verify exact mode/identity, prefix-only evidence, stressed costs, OOS and zero real order path.

**OPERATIONAL VERDICT:** Source research capability documented; runtime unverified.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 23. Snapback premium challenger — intraday research; prior contiguous same-session windows

STRATEGY: Snapback premium challenger  
STRATEGY ID: `snapback_intraday_cost_feasible_v1`  
MODE: intraday research; prior contiguous same-session windows  
LIVE / SIMULATION / ADVISORY: Shadow/research only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Exact genuine contract, timestamp and costs; prior-window evidence only.

**B. SIGNAL CORRECTNESS:** 75th percentile prior favorable premium excursion upper bound and stressed-cost screen. Distinct identity; no baseline results inherited.

**C. CONFIGURATION WORKFLOW:** Frozen challenger version and configuration; no live activation route proven.

**D. ENTRY LOGIC:** Shadow intent or research gate, never authorize actual orders.

**E. EXIT LOGIC:** Model-specific exit and costs, no verified broker fill.

**F. BROKER EXECUTION:** Code/docs explicitly disable live orders.

**G. RISK MANAGEMENT:** Futures margin/roll or premium roundtrip stressed costs; verify funding without invented leverage.

**H. BACKTEST ACCURACY:** Predeclared research trial, no corrected independent results verified.

**I. P&L RECONCILIATION:** Separate challenger ledger; modeled upper bound not fillable target.

**J. OUT-OF-SAMPLE RESULTS:** No verified current independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward sample.

**L. ECONOMIC VALIDATION:** Unknown.

**M. USER EXPERIENCE:** Explicit shadow/research label; current UI integration unknown.

**N. OPEN ISSUES:** ARC-RCA-007/013/025/027/056/058/059.

**O. ROOT CAUSES:** Vehicle/economic feasibility research, not proven live defect.

**P. DEPENDENCIES:** [backend/app/engines/snapback/challenger.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/snapback/challenger.py).

**Q. VERIFICATION REQUIREMENTS:** Verify exact mode/identity, prefix-only evidence, stressed costs, OOS and zero real order path.

**OPERATIONAL VERDICT:** Source research capability documented; runtime unverified.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 24. Gamma-Unwind — live_breakout native trigger

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: live_breakout native trigger  
LIVE / SIMULATION / ADVISORY: Potential originator only under native DTE/stop/session admission, not additional live horizon  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`, no full runtime verification.

**A. DATA QUALITY:** Base 1m, source signal 5m/display 15m, exact dated option OI/volume and synchronized quote evidence.

**B. SIGNAL CORRECTNESS:** tick-time breakout; fresh last trade and synchronized book; entry gates and tier eligibility; no trigger-specific corrected replay.

**C. CONFIGURATION WORKFLOW:** GammaMoveConfig entry_trigger validates live_breakout/closed_5m; owner/readback and effective config unknown.

**D. ENTRY LOGIC:** Native DTE<=1 intraday potential; swing/unknown refused. CV-04 stale book gap conditional.

**E. EXIT LOGIC:** Broker/both stop for real entry; target/stop policy and CV-17 exact residual.

**F. BROKER EXECUTION:** Canonical entry and durable fill/protection; actual broker path unverified.

**G. RISK MANAGEMENT:** Candidate fixed lots constrained by depth/spread/funding/stop distance; precedence unresolved.

**H. BACKTEST ACCURACY:** Historical six scenarios reuse one signal, not two independent trigger OOS trials.

**I. P&L RECONCILIATION:** Additive event accounting; actual fees and fills unverified.

**J. OUT-OF-SAMPLE RESULTS:** No trigger-specific independent OOS.

**K. FORWARD EVIDENCE:** No current authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Insufficient data.

**M. USER EXPERIENCE:** Board must show actual native trigger and hold refusal, not a fabricated live lane.

**N. OPEN ISSUES:** ARC-RCA-049/050/051; CV-04/17/18.

**O. ROOT CAUSES:** Quote freshness and quantity proof; no complete live bypass established.

**P. DEPENDENCIES:** [backend/app/engines/gamma_move/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/gamma_move/config.py); [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py).

**Q. VERIFICATION REQUIREMENTS:** Prove tick-time breakout; fresh last trade and synchronized book, exact timestamp, late session, funding delay, partial fill and broker stop quantity.

**OPERATIONAL VERDICT:** Native trigger source reviewed; unverified.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 25. Gamma-Unwind — closed_5m native trigger

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: closed_5m native trigger  
LIVE / SIMULATION / ADVISORY: Potential originator only under native DTE/stop/session admission, not additional live horizon  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`, no full runtime verification.

**A. DATA QUALITY:** Base 1m, source signal 5m/display 15m, exact dated option OI/volume and synchronized quote evidence.

**B. SIGNAL CORRECTNESS:** completed 5m candle; no partial bar or retrospectively priced entry; entry gates and tier eligibility; no trigger-specific corrected replay.

**C. CONFIGURATION WORKFLOW:** GammaMoveConfig entry_trigger validates live_breakout/closed_5m; owner/readback and effective config unknown.

**D. ENTRY LOGIC:** Native DTE<=1 intraday potential; swing/unknown refused. CV-04 stale book gap conditional.

**E. EXIT LOGIC:** Broker/both stop for real entry; target/stop policy and CV-17 exact residual.

**F. BROKER EXECUTION:** Canonical entry and durable fill/protection; actual broker path unverified.

**G. RISK MANAGEMENT:** Candidate fixed lots constrained by depth/spread/funding/stop distance; precedence unresolved.

**H. BACKTEST ACCURACY:** Historical six scenarios reuse one signal, not two independent trigger OOS trials.

**I. P&L RECONCILIATION:** Additive event accounting; actual fees and fills unverified.

**J. OUT-OF-SAMPLE RESULTS:** No trigger-specific independent OOS.

**K. FORWARD EVIDENCE:** No current authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Insufficient data.

**M. USER EXPERIENCE:** Board must show actual native trigger and hold refusal, not a fabricated live lane.

**N. OPEN ISSUES:** ARC-RCA-049/050/051; CV-04/17/18.

**O. ROOT CAUSES:** Quote freshness and quantity proof; no complete live bypass established.

**P. DEPENDENCIES:** [backend/app/engines/gamma_move/config.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/engines/gamma_move/config.py); [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py).

**Q. VERIFICATION REQUIREMENTS:** Prove completed 5m candle; no partial bar or retrospectively priced entry, exact timestamp, late session, funding delay, partial fill and broker stop quantity.

**OPERATIONAL VERDICT:** Native trigger source reviewed; unverified.

**ECONOMIC VERDICT:** Insufficient evidence.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 26. Syndicate legacy — 5m standalone

STRATEGY: Syndicate legacy  
STRATEGY ID: `legacy_syndicate`  
MODE: 5m standalone  
LIVE / SIMULATION / ADVISORY: Retired local authenticated paper only  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Source/historical inputs must be qualified by provenance and timestamps; actual data unverified.

**B. SIGNAL CORRECTNESS:** Kaufman efficiency, ATR, CLV, fractional Kelly and simulated position state machine. Current mathematical and economic validation incomplete.

**C. CONFIGURATION WORKFLOW:** Distinct legacy/advisory/historical configuration; not proof of present Arc authoring.

**D. ENTRY LOGIC:** Only capability allowed by current release scope; no new live orders inferred.

**E. EXIT LOGIC:** Model/legacy exit contract; actual lifecycle unknown.

**F. BROKER EXECUTION:** Do not treat documentation or a simulated terminal as broker authority. Current live origination not authorized by release allowlist.

**G. RISK MANAGEMENT:** Verify paper/advisory isolation, exact data/fees and no real exposure.

**H. BACKTEST ACCURACY:** Historical or demonstration results not corrected executable replay.

**I. P&L RECONCILIATION:** No authoritative current broker P&L attributed.

**J. OUT-OF-SAMPLE RESULTS:** No independent current OOS verified.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown; no profitability claim.

**M. USER EXPERIENCE:** Legacy/advisory/historical capability clearly differentiated from active strategies.

**N. OPEN ISSUES:** ARC-RCA-010/013/037/058/059; no new canonical bug asserted.

**O. ROOT CAUSES:** Scope and evidence boundaries; historical report not current runtime verification.

**P. DEPENDENCIES:** [syndicate-options-engine/syndicate_kite_engine.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/syndicate-options-engine/syndicate_kite_engine.py).

**Q. VERIFICATION REQUIREMENTS:** Confirm registration/route and exact scope read-only; preserve no-live restrictions; evaluate causal data, simulated costs and evidence without activating.

**OPERATIONAL VERDICT:** Inventory source or historical evidence only.

**ECONOMIC VERDICT:** No verified edge.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 27. Astro — day/month/now and simulation

STRATEGY: Astro  
STRATEGY ID: `astro_advisory`  
MODE: day/month/now and simulation  
LIVE / SIMULATION / ADVISORY: Advisory/model demonstration; no standalone release origination  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Source/historical inputs must be qualified by provenance and timestamps; actual data unverified.

**B. SIGNAL CORRECTNESS:** calendar/astrological forecast, model ATM delta 0.5; not scientifically established market predictor. Current mathematical and economic validation incomplete.

**C. CONFIGURATION WORKFLOW:** Distinct legacy/advisory/historical configuration; not proof of present Arc authoring.

**D. ENTRY LOGIC:** Only capability allowed by current release scope; no new live orders inferred.

**E. EXIT LOGIC:** Model/legacy exit contract; actual lifecycle unknown.

**F. BROKER EXECUTION:** Do not treat documentation or a simulated terminal as broker authority. Current live origination not authorized by release allowlist.

**G. RISK MANAGEMENT:** Verify paper/advisory isolation, exact data/fees and no real exposure.

**H. BACKTEST ACCURACY:** Historical or demonstration results not corrected executable replay.

**I. P&L RECONCILIATION:** No authoritative current broker P&L attributed.

**J. OUT-OF-SAMPLE RESULTS:** No independent current OOS verified.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown; no profitability claim.

**M. USER EXPERIENCE:** Legacy/advisory/historical capability clearly differentiated from active strategies.

**N. OPEN ISSUES:** ARC-RCA-010/013/037/058/059; no new canonical bug asserted.

**O. ROOT CAUSES:** Scope and evidence boundaries; historical report not current runtime verification.

**P. DEPENDENCIES:** [frontend/src/lib/astro/engine.ts](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/frontend/src/lib/astro/engine.ts).

**Q. VERIFICATION REQUIREMENTS:** Confirm registration/route and exact scope read-only; preserve no-live restrictions; evaluate causal data, simulated costs and evidence without activating.

**OPERATIONAL VERDICT:** Inventory source or historical evidence only.

**ECONOMIC VERDICT:** No verified edge.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

### 28. NIFTY ORB Options — 5m bars, 15m opening range (historical)

STRATEGY: NIFTY ORB Options  
STRATEGY ID: `historical_orb`  
MODE: 5m bars, 15m opening range (historical)  
LIVE / SIMULATION / ADVISORY: Historical documented; current standalone module/route not established  
CURRENT RUNTIME STATUS: UNKNOWN  
LAST VERIFIED COMMIT: inspected source `b535eca9bbcfc840f6f421404b0b447d9b925552`, no full runtime verification.

**A. DATA QUALITY:** Source/historical inputs must be qualified by provenance and timestamps; actual data unverified.

**B. SIGNAL CORRECTNESS:** historical ATR-normalized opening-range breakout, VWAP/slope/volume and regime filters. Current mathematical and economic validation incomplete.

**C. CONFIGURATION WORKFLOW:** Distinct legacy/advisory/historical configuration; not proof of present Arc authoring.

**D. ENTRY LOGIC:** Only capability allowed by current release scope; no new live orders inferred.

**E. EXIT LOGIC:** Model/legacy exit contract; actual lifecycle unknown.

**F. BROKER EXECUTION:** Do not treat documentation or a simulated terminal as broker authority. Current live origination not authorized by release allowlist.

**G. RISK MANAGEMENT:** Verify paper/advisory isolation, exact data/fees and no real exposure.

**H. BACKTEST ACCURACY:** Historical or demonstration results not corrected executable replay.

**I. P&L RECONCILIATION:** No authoritative current broker P&L attributed.

**J. OUT-OF-SAMPLE RESULTS:** No independent current OOS verified.

**K. FORWARD EVIDENCE:** No authoritative forward evidence.

**L. ECONOMIC VALIDATION:** Unknown; no profitability claim.

**M. USER EXPERIENCE:** Legacy/advisory/historical capability clearly differentiated from active strategies.

**N. OPEN ISSUES:** ARC-RCA-010/013/037/058/059; no new canonical bug asserted.

**O. ROOT CAUSES:** Scope and evidence boundaries; historical report not current runtime verification.

**P. DEPENDENCIES:** [docs/strategy/nifty-orb-options/IMPLEMENTATION_STATUS.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/strategy/nifty-orb-options/IMPLEMENTATION_STATUS.md).

**Q. VERIFICATION REQUIREMENTS:** Confirm registration/route and exact scope read-only; preserve no-live restrictions; evaluate causal data, simulated costs and evidence without activating.

**OPERATIONAL VERDICT:** Inventory source or historical evidence only.

**ECONOMIC VERDICT:** No verified edge.

**RELEASE READINESS:** No promotion or live authorization claimed. Existing scope preserved.

**EVIDENCE GAPS:** actual runtime/tenant identity, integrated test result, corrected historical and forward evidence unavailable.

## 3. Scope reconciliation

28 supplementary A–Q records, 476 named fields. Combined with 17 active-scope records, 45 assessment records, not 45 live strategies. All explicit native mode/timeframe axes inventoried; configurable cross-products (e.g. Intraday three evaluators by six intervals, Adaptive Edge V1/V2 by four intervals, Navigator source/signal switches) are enumerated within Q rather than represented as independently authorized modes. Historical ORB registration, current deployed routes and any dynamically registered external/custom rule remain unknown; no claim every method in the 5870-entry tree was read. No verified arbitrary custom strategy CRUD/version/publish surface established. Scope inventory is now materially expanded; actual runtime and full exhaustive path tracing still pending. No execution changes, risk settings, merge, deployment or real broker action.
