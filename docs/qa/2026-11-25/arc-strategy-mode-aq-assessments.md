# Arc — individual A–Q strategy-mode readiness reports

Audit date 2026-11-25. Section 16 of uploaded sterlingaudit.docx requires A–Q reports. Section 3 restricts work to investigation/documentation. Main readback b535eca9bbcfc840f6f421404b0b447d9b925552; candidates #830 5ffff987fc56800630b7bdcfaf061f6c912d8709, #831 f8ef31de48c10d2f143691eeb96d9bb4c672e219, #833 861c05c1fcdf63112bfc9facca635c5bb11a5e6e, all draft/unmerged. Source review, not runtime attestation. No new executable checks in this continuation. Existing 64 reported targeted probes (33 pass/31 fail) are recorded in [candidate verification](arc-implementation-candidate-verification.md); not rerun or independently re-certified here. [Master register](arc-master-strategy-issue-register.md) retains 61 canonical records; [G0–G9 contract](arc-strategy-readiness-acceptance-spec.md) governs each row. Each report is populated; UNKNOWN is an evidence gap, not acceptance. No corrected market replay.

## Source and scope key

- [backend/app/core/release_scope.py](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/backend/app/core/release_scope.py): four potential live originators, not current permission. [backend/app/core/lane_registry.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/core/lane_registry.py): ten declared SuperTrend/Snapback lanes.
- [backend/app/core/horizon.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/core/horizon.py) and [backend/app/core/mode_execution.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/core/mode_execution.py): ultra 20m, scalp 90m, intraday 15:20 IST; overnight freezes expected three-session ceiling rather than generic five-session emergency ceiling, with broker protection and two-calendar-day expiry buffer; swing 15 sessions. Account-level concurrency caps and calendar decisions need proof.
- ST: [backend/app/services/kite_engine/backtest.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/backtest.py), [backend/app/services/kite_engine/backtest_service.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/backtest_service.py), [backend/app/services/kite_engine/service.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/service.py), [backend/app/services/kite_engine/execution_lifecycle.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/kite_engine/execution_lifecycle.py); [docs/operations/supertrend_mode_sweep_2026-10-22.json](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/supertrend_mode_sweep_2026-10-22.json) (underlying OOS, 3 bps modeled costs, all accepted=false).
- SB: [backend/app/services/snapback_dispatcher.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/snapback_dispatcher.py), [backend/app/services/snapback_live_executor.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/snapback_live_executor.py), [backend/app/services/snapback_reconciliation.py](https://github.com/nageshmadaram/sterling/blob/f8ef31de48c10d2f143691eeb96d9bb4c672e219/backend/app/services/snapback_reconciliation.py); [docs/operations/snapback_timeframes_backtest_2026-10-22.json](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/snapback_timeframes_backtest_2026-10-22.json); [docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/2026-10-27/SNAPBACK_RESEARCH_RESTATEMENT_AND_GATES.md).
- GM: [backend/app/services/gamma_move_runner.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/gamma_move_runner.py); [docs/operations/gamma_modes_backtest_2026-10-21.json](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/operations/gamma_modes_backtest_2026-10-21.json). One signal reused across six scenarios, 15 listed sessions incomplete; no independent lane economic proof. hold_for_dte returns intraday for DTE<=1 else swing; hold_gate refuses real-money swing and monitor-only intraday. Research scenarios do not establish separate live lanes.
- PR: [backend/app/services/price_rules.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/price_rules.py), [backend/app/api/v1/endpoints/price_rules.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/api/v1/endpoints/price_rules.py), [docs/price-rules.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/price-rules.md). Exact long index CE/PE, NFO/BFO NRML. Manual and conditional triggers assessed together; no generic five-mode definition.
- Shared: [backend/app/services/execution_service.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/execution_service.py), [backend/app/services/shared_risk.py](https://github.com/nageshmadaram/sterling/blob/861c05c1fcdf63112bfc9facca635c5bb11a5e6e/backend/app/services/shared_risk.py), [docs/evidence/PROMOTION_POLICY.md](https://github.com/nageshmadaram/sterling/blob/b535eca9bbcfc840f6f421404b0b447d9b925552/docs/evidence/PROMOTION_POLICY.md). Documentary economic waiver is not current effective authorization; Snapback AUTO has separate evidence/waiver/sim logic. Verify actual flags read-only.

## Common proof obligations (incorporated into Q for every report)

Q0 authentic dated instrument master, raw historical and quote timestamps, exact config and user/account scope, provider outages typed; Q1 authoring/permissions/revision persistence and stable refusal waterfall; Q2 prefix-invariant signals and chronological order lifecycle; Q3 duplicate, stale, partial, missing quantity, unknown acknowledgement, concurrent exit/protection, account switching and restart fault injection, no unauthorized increase or loss of exit path; Q4 cash/margin/fees and strict risk precedence, owned residual and marked-vs-realized P&L; Q5 per-mode frozen OOS, day-clustered lower 95% CI >0, 60 observed sessions, 300 authoritative trades, baseline/2x/3x friction, top ~1% removal, <=10% MTM drawdown, >=95% evidence coverage and no unresolved exposure as documentary promotion-review standards; Q6 exact integrated backend/frontend/type/E2E/release tests plus authenticated read-only receipts and independent approval. Existing waiver and safety policy unchanged. No current runtime claims.

## 1. SuperTrend — Ultra-scalping

STRATEGY: SuperTrend  
STRATEGY ID: `sterling-kite`  
MODE: Ultra-scalping  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane (potential originator); actual live/sim permission unknown  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 1m HA source bars and dated underlying/option identity required. Candidate selects matching interval; original real provider completeness unverified.

**B. SIGNAL CORRECTNESS:** Triple SuperTrend/HA live signal versus unified two-ST+EMA surrogate; dedicated shared functions closer but CV-02 short mask and CV-03 identity differ. Golden vectors for 1m.

**C. CONFIGURATION WORKFLOW:** Mode/timeframe candidate selector; verify account-owned settings revision, preset overwrite, actual allow_short and effective defaults.

**D. ENTRY LOGIC:** Closed signal then next observable open; canonical session, freshness, capital and 12 new entries/session, 1 concurrent positions policy. Candidate replay cap per instrument only. 

**E. EXIT LOGIC:** 20-minute deadline, same session; tick execution. Candidate signal-grid open estimate is not exact execution; CV-01, CV-07 and CV-08 remain. 

**F. BROKER EXECUTION:** Canonical journal and broker protection; CV-09 residual accounting, CV-12 identity, CV-13 serialization conditional gaps. No live runtime proof.

**G. RISK MANAGEMENT:** Directional fill envelope candidate and manual realized+MTM checks; CV-05 precedence unresolved. Prove fee/margin and 1-position portfolio cap.

**H. BACKTEST ACCURACY:** Dedicated candidate uses next-open and policy constraints but expiry contamination/terminal marks reproduced in prior report; unified surrogate not parity.

**I. P&L RECONCILIATION:** CV-08/09/10/11: separate marks, authoritative fills, realized fees and calibration events; no verified reconciled Ultra-scalping ledger.

**J. OUT-OF-SAMPLE RESULTS:** October 22 underlying OOS report: 985 trades, -2.96 bps mean, 26.3% wins, accepted=false. Not actual option-account P&L.

**K. FORWARD EVIDENCE:** No corrected lane-specific authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Historical negative underlying expectancy under reported model. Actual option economic suitability unknown; do not tune to holdout.

**M. USER EXPERIENCE:** Show actual horizon, provider, model scope, refusal, risk budget, stop and residual; no REAL/ready badge from source patch.

**N. OPEN ISSUES:** CV-01/02/03/05/06/07/08/09/10/11/12/13/18/20; ARC-RCA-007/012/025/030/033/059.

**O. ROOT CAUSES:** Causal event-time/identity mismatch, non-idempotent conditional projection, missing actual execution and risk contract evidence.

**P. DEPENDENCIES:** Data loader #830, accounting #831, admission/replay #833, session calendar, durable journal, broker identity and calibration; integration not proven.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Prove tick order after closed 1m signal, 20m deadline and quote-age budget.

**OPERATIONAL VERDICT:** Unverified; reproduced candidate boundary defects and integration gaps.

**ECONOMIC VERDICT:** Negative historical underlying OOS; corrected option expectancy unknown.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 2. SuperTrend — Scalping

STRATEGY: SuperTrend  
STRATEGY ID: `sterling-kite`  
MODE: Scalping  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane (potential originator); actual live/sim permission unknown  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 1/3/5m HA source bars and dated underlying/option identity required. Candidate selects matching interval; original real provider completeness unverified.

**B. SIGNAL CORRECTNESS:** Triple SuperTrend/HA live signal versus unified two-ST+EMA surrogate; dedicated shared functions closer but CV-02 short mask and CV-03 identity differ. Golden vectors for 1/3/5m.

**C. CONFIGURATION WORKFLOW:** Mode/timeframe candidate selector; verify account-owned settings revision, preset overwrite, actual allow_short and effective defaults.

**D. ENTRY LOGIC:** Closed signal then next observable open; canonical session, freshness, capital and 6 new entries/session, 2 concurrent positions policy. Candidate replay cap per instrument only. 

**E. EXIT LOGIC:** 90-minute deadline, same session; 1m execution. Candidate signal-grid open estimate is not exact execution; CV-01, CV-07 and CV-08 remain. 

**F. BROKER EXECUTION:** Canonical journal and broker protection; CV-09 residual accounting, CV-12 identity, CV-13 serialization conditional gaps. No live runtime proof.

**G. RISK MANAGEMENT:** Directional fill envelope candidate and manual realized+MTM checks; CV-05 precedence unresolved. Prove fee/margin and 2-position portfolio cap.

**H. BACKTEST ACCURACY:** Dedicated candidate uses next-open and policy constraints but expiry contamination/terminal marks reproduced in prior report; unified surrogate not parity.

**I. P&L RECONCILIATION:** CV-08/09/10/11: separate marks, authoritative fills, realized fees and calibration events; no verified reconciled Scalping ledger.

**J. OUT-OF-SAMPLE RESULTS:** October 22 underlying OOS report: 250 trades, -1.47 bps mean, 42% wins, accepted=false. Not actual option-account P&L.

**K. FORWARD EVIDENCE:** No corrected lane-specific authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Historical negative underlying expectancy under reported model. Actual option economic suitability unknown; do not tune to holdout.

**M. USER EXPERIENCE:** Show actual horizon, provider, model scope, refusal, risk budget, stop and residual; no REAL/ready badge from source patch.

**N. OPEN ISSUES:** CV-01/02/03/05/06/07/08/09/10/11/12/13/18/20; ARC-RCA-007/012/025/030/033/059.

**O. ROOT CAUSES:** Causal event-time/identity mismatch, non-idempotent conditional projection, missing actual execution and risk contract evidence.

**P. DEPENDENCIES:** Data loader #830, accounting #831, admission/replay #833, session calendar, durable journal, broker identity and calibration; integration not proven.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify each interval, partial-exit resizing, cooldown/entry-cap interaction.

**OPERATIONAL VERDICT:** Unverified; reproduced candidate boundary defects and integration gaps.

**ECONOMIC VERDICT:** Negative historical underlying OOS; corrected option expectancy unknown.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 3. SuperTrend — Intraday

STRATEGY: SuperTrend  
STRATEGY ID: `sterling-kite`  
MODE: Intraday  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane (potential originator); actual live/sim permission unknown  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 5/15/30m HA source bars and dated underlying/option identity required. Candidate selects matching interval; original real provider completeness unverified.

**B. SIGNAL CORRECTNESS:** Triple SuperTrend/HA live signal versus unified two-ST+EMA surrogate; dedicated shared functions closer but CV-02 short mask and CV-03 identity differ. Golden vectors for 5/15/30m.

**C. CONFIGURATION WORKFLOW:** Mode/timeframe candidate selector; verify account-owned settings revision, preset overwrite, actual allow_short and effective defaults.

**D. ENTRY LOGIC:** Closed signal then next observable open; canonical session, freshness, capital and 3 new entries/session, 2 concurrent positions policy. Candidate replay cap per instrument only. 

**E. EXIT LOGIC:** 15:20 IST square-off; 1m execution. Candidate signal-grid open estimate is not exact execution; CV-01, CV-07 and CV-08 remain. 

**F. BROKER EXECUTION:** Canonical journal and broker protection; CV-09 residual accounting, CV-12 identity, CV-13 serialization conditional gaps. No live runtime proof.

**G. RISK MANAGEMENT:** Directional fill envelope candidate and manual realized+MTM checks; CV-05 precedence unresolved. Prove fee/margin and 2-position portfolio cap.

**H. BACKTEST ACCURACY:** Dedicated candidate uses next-open and policy constraints but expiry contamination/terminal marks reproduced in prior report; unified surrogate not parity.

**I. P&L RECONCILIATION:** CV-08/09/10/11: separate marks, authoritative fills, realized fees and calibration events; no verified reconciled Intraday ledger.

**J. OUT-OF-SAMPLE RESULTS:** October 22 underlying OOS report: 85 trades, -4.82 bps mean, 40% wins, accepted=false. Not actual option-account P&L.

**K. FORWARD EVIDENCE:** No corrected lane-specific authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Historical negative underlying expectancy under reported model. Actual option economic suitability unknown; do not tune to holdout.

**M. USER EXPERIENCE:** Show actual horizon, provider, model scope, refusal, risk budget, stop and residual; no REAL/ready badge from source patch.

**N. OPEN ISSUES:** CV-01/02/03/05/06/07/08/09/10/11/12/13/18/20; ARC-RCA-007/012/025/030/033/059.

**O. ROOT CAUSES:** Causal event-time/identity mismatch, non-idempotent conditional projection, missing actual execution and risk contract evidence.

**P. DEPENDENCIES:** Data loader #830, accounting #831, admission/replay #833, session calendar, durable journal, broker identity and calibration; integration not proven.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify cutoff on shortened sessions and failed square-off remains unresolved, never overnight.

**OPERATIONAL VERDICT:** Unverified; reproduced candidate boundary defects and integration gaps.

**ECONOMIC VERDICT:** Negative historical underlying OOS; corrected option expectancy unknown.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 4. SuperTrend — Overnight

STRATEGY: SuperTrend  
STRATEGY ID: `sterling-kite`  
MODE: Overnight  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane (potential originator); actual live/sim permission unknown  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 30/60m HA source bars and dated underlying/option identity required. Candidate selects matching interval; original real provider completeness unverified.

**B. SIGNAL CORRECTNESS:** Triple SuperTrend/HA live signal versus unified two-ST+EMA surrogate; dedicated shared functions closer but CV-02 short mask and CV-03 identity differ. Golden vectors for 30/60m.

**C. CONFIGURATION WORKFLOW:** Mode/timeframe candidate selector; verify account-owned settings revision, preset overwrite, actual allow_short and effective defaults.

**D. ENTRY LOGIC:** Closed signal then next observable open; canonical session, freshness, capital and 2 new entries/session, 3 concurrent positions policy. Candidate replay cap per instrument only. Exact listed expiry required; modeled overnight refused.

**E. EXIT LOGIC:** three-session frozen exit, two-calendar-day expiry buffer, no closed-session gap; 1m execution. Candidate signal-grid open estimate is not exact execution; CV-01, CV-07 and CV-08 remain. 

**F. BROKER EXECUTION:** Canonical journal and broker protection; CV-09 residual accounting, CV-12 identity, CV-13 serialization conditional gaps. No live runtime proof.

**G. RISK MANAGEMENT:** Directional fill envelope candidate and manual realized+MTM checks; CV-05 precedence unresolved. Prove fee/margin and 3-position portfolio cap.

**H. BACKTEST ACCURACY:** Dedicated candidate uses next-open and policy constraints but expiry contamination/terminal marks reproduced in prior report; unified surrogate not parity.

**I. P&L RECONCILIATION:** CV-08/09/10/11: separate marks, authoritative fills, realized fees and calibration events; no verified reconciled Overnight ledger.

**J. OUT-OF-SAMPLE RESULTS:** October 22 underlying OOS report: 24 trades, -13.79 bps mean, 37.5% wins, accepted=false. Not actual option-account P&L.

**K. FORWARD EVIDENCE:** No corrected lane-specific authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Historical negative underlying expectancy under reported model. Actual option economic suitability unknown; do not tune to holdout.

**M. USER EXPERIENCE:** Show actual horizon, provider, model scope, refusal, risk budget, stop and residual; no REAL/ready badge from source patch.

**N. OPEN ISSUES:** CV-01/02/03/05/06/07/08/09/10/11/12/13/18/20; ARC-RCA-007/012/025/030/033/059.

**O. ROOT CAUSES:** Causal event-time/identity mismatch, non-idempotent conditional projection, missing actual execution and risk contract evidence.

**P. DEPENDENCIES:** Data loader #830, accounting #831, admission/replay #833, session calendar, durable journal, broker identity and calibration; integration not proven.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify Friday/holiday refusal, carry gap exit, dated expiry and missing calendar refusal.

**OPERATIONAL VERDICT:** Unverified; reproduced candidate boundary defects and integration gaps.

**ECONOMIC VERDICT:** Negative historical underlying OOS; corrected option expectancy unknown.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 5. SuperTrend — Swing

STRATEGY: SuperTrend  
STRATEGY ID: `sterling-kite`  
MODE: Swing  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane (potential originator); actual live/sim permission unknown  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 60m HA source bars and dated underlying/option identity required. Candidate selects matching interval; original real provider completeness unverified.

**B. SIGNAL CORRECTNESS:** Triple SuperTrend/HA live signal versus unified two-ST+EMA surrogate; dedicated shared functions closer but CV-02 short mask and CV-03 identity differ. Golden vectors for 60m.

**C. CONFIGURATION WORKFLOW:** Mode/timeframe candidate selector; verify account-owned settings revision, preset overwrite, actual allow_short and effective defaults.

**D. ENTRY LOGIC:** Closed signal then next observable open; canonical session, freshness, capital and 2 new entries/session, 4 concurrent positions policy. Candidate replay cap per instrument only. 

**E. EXIT LOGIC:** 15-session hard ceiling; 1m execution. Candidate signal-grid open estimate is not exact execution; CV-01, CV-07 and CV-08 remain. Never infer listed expiry from modeled DTE.

**F. BROKER EXECUTION:** Canonical journal and broker protection; CV-09 residual accounting, CV-12 identity, CV-13 serialization conditional gaps. No live runtime proof.

**G. RISK MANAGEMENT:** Directional fill envelope candidate and manual realized+MTM checks; CV-05 precedence unresolved. Prove fee/margin and 4-position portfolio cap.

**H. BACKTEST ACCURACY:** Dedicated candidate uses next-open and policy constraints but expiry contamination/terminal marks reproduced in prior report; unified surrogate not parity.

**I. P&L RECONCILIATION:** CV-08/09/10/11: separate marks, authoritative fills, realized fees and calibration events; no verified reconciled Swing ledger.

**J. OUT-OF-SAMPLE RESULTS:** October 22 underlying OOS report: 24 trades, -22.41 bps mean, 12.5% wins, accepted=false. Not actual option-account P&L.

**K. FORWARD EVIDENCE:** No corrected lane-specific authoritative forward sample verified.

**L. ECONOMIC VALIDATION:** Historical negative underlying expectancy under reported model. Actual option economic suitability unknown; do not tune to holdout.

**M. USER EXPERIENCE:** Show actual horizon, provider, model scope, refusal, risk budget, stop and residual; no REAL/ready badge from source patch.

**N. OPEN ISSUES:** CV-01/02/03/05/06/07/08/09/10/11/12/13/18/20; ARC-RCA-007/012/025/030/033/059.

**O. ROOT CAUSES:** Causal event-time/identity mismatch, non-idempotent conditional projection, missing actual execution and risk contract evidence.

**P. DEPENDENCIES:** Data loader #830, accounting #831, admission/replay #833, session calendar, durable journal, broker identity and calibration; integration not proven.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify cross-session trailing, expiry cap, calibration durability and exact remaining inventory.

**OPERATIONAL VERDICT:** Unverified; reproduced candidate boundary defects and integration gaps.

**ECONOMIC VERDICT:** Negative historical underlying OOS; corrected option expectancy unknown.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 6. Snapback — Ultra-scalping

STRATEGY: Snapback  
STRATEGY ID: `snapback`  
MODE: Ultra-scalping  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane; AUTO promotion/sim/waiver and actual permission unverified  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `f8ef31de48c10d2f143691eeb96d9bb4c672e219`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 1m option candles; causal timestamps, exact option expiry and synchronized evidence.

**B. SIGNAL CORRECTNESS:** Option reversal; ADX/EMA configuration and unimplemented PCR/OI/VWAP switches explicitly refused in candidate. Frozen indicator vectors and config hash.

**C. CONFIGURATION WORKFLOW:** Owner-scoped versioned Ultra-scalping settings; filter switches, threshold effective state and day limits. Candidate rule hash changes require fresh evidence.

**D. ENTRY LOGIC:** Canonical eligibility plus account, plan, quote and risk approval. 12 session entries/1 concurrency declared mode ceilings; candidate daily cap, cooldown and loss-date controls. 

**E. EXIT LOGIC:** 20-minute deadline, same session; tick execution. Broker stop quantity must cover owned remainder, no orphan hedge or stop.

**F. BROKER EXECUTION:** Executor compares exact scaled hedge_qty; CV-19 helper accepts positive partial hedge, shared CV-18/20 reconciliation weak. No demonstrated downstream bypass.

**G. RISK MANAGEMENT:** 2% max strategy risk source; effective capital/margin and INR override policy unverified. Separate open-date count from close-date loss/cooldown; account MTM still required.

**H. BACKTEST ACCURACY:** Observed option OHLC with modeled fills; same-bar and execution-timeframe proof outstanding. Candidate refuses unsupported filters; no corrected replay.

**I. P&L RECONCILIATION:** Actual option/futures per-leg fills, fees and net/MTM reconciliation required; partial leg cannot count as closed paired campaign.

**J. OUT-OF-SAMPLE RESULTS:** 8 contracts; 190 modeled-execution trades; net INR 19,944; 2 profitable contracts; 49.5% average win rate. No mode-specific untouched OOS/authoritative sample established.

**K. FORWARD EVIDENCE:** No current lane-specific authoritative forward sample read back; sim training not equivalent to promotion.

**L. ECONOMIC VALIDATION:** Historical sample not sufficient to validate expected return. No corrected performance claim.

**M. USER EXPERIENCE:** Show lane, effective ADX, unsupported knobs, actual hedge progress and blocked reasons; verify UI against backend, including recovery.

**N. OPEN ISSUES:** CV-05/06/13/18/19/20; ARC-RCA-027/028/029/044/045/046/058/061.

**O. ROOT CAUSES:** Incomplete provenance, configuration semantics, partial hedge/protection status checks and missing integrated evidence.

**P. DEPENDENCIES:** #831 risk/day/filter changes, exact historical option/futures data, calendar, execution plan store, canonical journal/ledger, shared risk.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Prove tick order after closed 1m signal, 20m deadline and quote-age budget.

**OPERATIONAL VERDICT:** Unverified; local hedge/protection boundary defects require end-to-end verification.

**ECONOMIC VERDICT:** Insufficient independent authoritative economic evidence.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 7. Snapback — Scalping

STRATEGY: Snapback  
STRATEGY ID: `snapback`  
MODE: Scalping  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane; AUTO promotion/sim/waiver and actual permission unverified  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `f8ef31de48c10d2f143691eeb96d9bb4c672e219`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 1/3/5m option candles; causal timestamps, exact option expiry and synchronized evidence.

**B. SIGNAL CORRECTNESS:** Option reversal; ADX/EMA configuration and unimplemented PCR/OI/VWAP switches explicitly refused in candidate. Frozen indicator vectors and config hash.

**C. CONFIGURATION WORKFLOW:** Owner-scoped versioned Scalping settings; filter switches, threshold effective state and day limits. Candidate rule hash changes require fresh evidence.

**D. ENTRY LOGIC:** Canonical eligibility plus account, plan, quote and risk approval. 6 session entries/2 concurrency declared mode ceilings; candidate daily cap, cooldown and loss-date controls. 

**E. EXIT LOGIC:** 90-minute deadline, same session; 1m execution. Broker stop quantity must cover owned remainder, no orphan hedge or stop.

**F. BROKER EXECUTION:** Executor compares exact scaled hedge_qty; CV-19 helper accepts positive partial hedge, shared CV-18/20 reconciliation weak. No demonstrated downstream bypass.

**G. RISK MANAGEMENT:** 2% max strategy risk source; effective capital/margin and INR override policy unverified. Separate open-date count from close-date loss/cooldown; account MTM still required.

**H. BACKTEST ACCURACY:** Observed option OHLC with modeled fills; same-bar and execution-timeframe proof outstanding. Candidate refuses unsupported filters; no corrected replay.

**I. P&L RECONCILIATION:** Actual option/futures per-leg fills, fees and net/MTM reconciliation required; partial leg cannot count as closed paired campaign.

**J. OUT-OF-SAMPLE RESULTS:** 8 contracts; 190 modeled-execution trades; net INR 19,630; 2 profitable contracts; 49.5% average win rate. Overlap with ultra sample prevents independent pooling.

**K. FORWARD EVIDENCE:** No current lane-specific authoritative forward sample read back; sim training not equivalent to promotion.

**L. ECONOMIC VALIDATION:** Historical sample not sufficient to validate expected return. No corrected performance claim.

**M. USER EXPERIENCE:** Show lane, effective ADX, unsupported knobs, actual hedge progress and blocked reasons; verify UI against backend, including recovery.

**N. OPEN ISSUES:** CV-05/06/13/18/19/20; ARC-RCA-027/028/029/044/045/046/058/061.

**O. ROOT CAUSES:** Incomplete provenance, configuration semantics, partial hedge/protection status checks and missing integrated evidence.

**P. DEPENDENCIES:** #831 risk/day/filter changes, exact historical option/futures data, calendar, execution plan store, canonical journal/ledger, shared risk.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify each interval, partial-exit resizing, cooldown/entry-cap interaction.

**OPERATIONAL VERDICT:** Unverified; local hedge/protection boundary defects require end-to-end verification.

**ECONOMIC VERDICT:** Insufficient independent authoritative economic evidence.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 8. Snapback — Intraday

STRATEGY: Snapback  
STRATEGY ID: `snapback`  
MODE: Intraday  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane; AUTO promotion/sim/waiver and actual permission unverified  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `f8ef31de48c10d2f143691eeb96d9bb4c672e219`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 5/15/30m option candles; causal timestamps, exact option expiry and synchronized evidence.

**B. SIGNAL CORRECTNESS:** Option reversal; ADX/EMA configuration and unimplemented PCR/OI/VWAP switches explicitly refused in candidate. Frozen indicator vectors and config hash.

**C. CONFIGURATION WORKFLOW:** Owner-scoped versioned Intraday settings; filter switches, threshold effective state and day limits. Candidate rule hash changes require fresh evidence.

**D. ENTRY LOGIC:** Canonical eligibility plus account, plan, quote and risk approval. 3 session entries/2 concurrency declared mode ceilings; candidate daily cap, cooldown and loss-date controls. 

**E. EXIT LOGIC:** 15:20 IST square-off; 1m execution. Broker stop quantity must cover owned remainder, no orphan hedge or stop.

**F. BROKER EXECUTION:** Executor compares exact scaled hedge_qty; CV-19 helper accepts positive partial hedge, shared CV-18/20 reconciliation weak. No demonstrated downstream bypass.

**G. RISK MANAGEMENT:** 2% max strategy risk source; effective capital/margin and INR override policy unverified. Separate open-date count from close-date loss/cooldown; account MTM still required.

**H. BACKTEST ACCURACY:** Observed option OHLC with modeled fills; same-bar and execution-timeframe proof outstanding. Candidate refuses unsupported filters; no corrected replay.

**I. P&L RECONCILIATION:** Actual option/futures per-leg fills, fees and net/MTM reconciliation required; partial leg cannot count as closed paired campaign.

**J. OUT-OF-SAMPLE RESULTS:** 11 contracts; zero trades. No opportunities inferred; data/warmup/refusal waterfall missing.

**K. FORWARD EVIDENCE:** No current lane-specific authoritative forward sample read back; sim training not equivalent to promotion.

**L. ECONOMIC VALIDATION:** Historical sample not sufficient to validate expected return. No corrected performance claim.

**M. USER EXPERIENCE:** Show lane, effective ADX, unsupported knobs, actual hedge progress and blocked reasons; verify UI against backend, including recovery.

**N. OPEN ISSUES:** CV-05/06/13/18/19/20; ARC-RCA-027/028/029/044/045/046/058/061.

**O. ROOT CAUSES:** Incomplete provenance, configuration semantics, partial hedge/protection status checks and missing integrated evidence.

**P. DEPENDENCIES:** #831 risk/day/filter changes, exact historical option/futures data, calendar, execution plan store, canonical journal/ledger, shared risk.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify cutoff on shortened sessions and failed square-off remains unresolved, never overnight.

**OPERATIONAL VERDICT:** Unverified; local hedge/protection boundary defects require end-to-end verification.

**ECONOMIC VERDICT:** Insufficient independent authoritative economic evidence.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 9. Snapback — Overnight

STRATEGY: Snapback  
STRATEGY ID: `snapback`  
MODE: Overnight  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane; AUTO promotion/sim/waiver and actual permission unverified  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `f8ef31de48c10d2f143691eeb96d9bb4c672e219`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Completed 30/60m option candles; causal timestamps, exact option expiry and synchronized evidence.

**B. SIGNAL CORRECTNESS:** Option reversal; ADX/EMA configuration and unimplemented PCR/OI/VWAP switches explicitly refused in candidate. Frozen indicator vectors and config hash.

**C. CONFIGURATION WORKFLOW:** Owner-scoped versioned Overnight settings; filter switches, threshold effective state and day limits. Candidate rule hash changes require fresh evidence.

**D. ENTRY LOGIC:** Canonical eligibility plus account, plan, quote and risk approval. 2 session entries/3 concurrency declared mode ceilings; candidate daily cap, cooldown and loss-date controls. Carry expiry/gap proof.

**E. EXIT LOGIC:** three-session frozen exit, two-calendar-day expiry buffer, no closed-session gap; 1m execution. Broker stop quantity must cover owned remainder, no orphan hedge or stop.

**F. BROKER EXECUTION:** Executor compares exact scaled hedge_qty; CV-19 helper accepts positive partial hedge, shared CV-18/20 reconciliation weak. No demonstrated downstream bypass.

**G. RISK MANAGEMENT:** 2% max strategy risk source; effective capital/margin and INR override policy unverified. Separate open-date count from close-date loss/cooldown; account MTM still required.

**H. BACKTEST ACCURACY:** Observed option OHLC with modeled fills; same-bar and execution-timeframe proof outstanding. Candidate refuses unsupported filters; no corrected replay.

**I. P&L RECONCILIATION:** Actual option/futures per-leg fills, fees and net/MTM reconciliation required; partial leg cannot count as closed paired campaign.

**J. OUT-OF-SAMPLE RESULTS:** 9 contracts; zero trades. Missing data and carry restrictions must be distinguished from no edge.

**K. FORWARD EVIDENCE:** No current lane-specific authoritative forward sample read back; sim training not equivalent to promotion.

**L. ECONOMIC VALIDATION:** Historical sample not sufficient to validate expected return. No corrected performance claim.

**M. USER EXPERIENCE:** Show lane, effective ADX, unsupported knobs, actual hedge progress and blocked reasons; verify UI against backend, including recovery.

**N. OPEN ISSUES:** CV-05/06/13/18/19/20; ARC-RCA-027/028/029/044/045/046/058/061.

**O. ROOT CAUSES:** Incomplete provenance, configuration semantics, partial hedge/protection status checks and missing integrated evidence.

**P. DEPENDENCIES:** #831 risk/day/filter changes, exact historical option/futures data, calendar, execution plan store, canonical journal/ledger, shared risk.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus Verify Friday/holiday refusal, carry gap exit, dated expiry and missing calendar refusal.

**OPERATIONAL VERDICT:** Unverified; local hedge/protection boundary defects require end-to-end verification.

**ECONOMIC VERDICT:** Insufficient independent authoritative economic evidence.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 10. Snapback — Swing

STRATEGY: Snapback  
STRATEGY ID: `snapback`  
MODE: Swing  
LIVE / SIMULATION / ADVISORY: Declared LIVE_MINIMUM lane; AUTO promotion/sim/waiver and actual permission unverified  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `f8ef31de48c10d2f143691eeb96d9bb4c672e219`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Daily underlying lineage, date-effective option and futures contracts, synchronized hedge quote/margin.

**B. SIGNAL CORRECTNESS:** Daily swing lineage and hedge selection; do not substitute scalp. Frozen indicator vectors and config hash.

**C. CONFIGURATION WORKFLOW:** Owner-scoped versioned Swing settings; hedge ratios and contract expiry. Candidate rule hash changes require fresh evidence.

**D. ENTRY LOGIC:** Canonical eligibility plus account, plan, quote and risk approval. 2 session entries/4 concurrency declared mode ceilings; hedge to actual confirmed option fill. 

**E. EXIT LOGIC:** Daily swing protection and paired hedge exit lifecycle. Broker stop quantity must cover owned remainder, no orphan hedge or stop.

**F. BROKER EXECUTION:** Executor compares exact scaled hedge_qty; CV-19 helper accepts positive partial hedge, shared CV-18/20 reconciliation weak. No demonstrated downstream bypass.

**G. RISK MANAGEMENT:** 2% max strategy risk source; effective capital/margin and INR override policy unverified. Hedge margin and basis risk.

**H. BACKTEST ACCURACY:** Modeled daily premiums/hedge, not actual listed executions. Candidate refuses unsupported filters; no corrected replay.

**I. P&L RECONCILIATION:** Actual option/futures per-leg fills, fees and net/MTM reconciliation required; partial leg cannot count as closed paired campaign.

**J. OUT-OF-SAMPLE RESULTS:** Daily modeled gate-on/no-hedge 69 trades, INR 323,144 one-lot aggregate; separate modeled OOS 198 trades, 13.05% drawdown. Modeled OOS sample below 300 authoritative-trade standard and drawdown above 10%.

**K. FORWARD EVIDENCE:** No current lane-specific authoritative forward sample read back; sim training not equivalent to promotion.

**L. ECONOMIC VALIDATION:** Historical modeled swing result insufficient for research standards. No corrected performance claim.

**M. USER EXPERIENCE:** Show lane, effective ADX, unsupported knobs, actual hedge progress and blocked reasons; verify UI against backend, including recovery.

**N. OPEN ISSUES:** CV-05/06/13/18/19/20; ARC-RCA-027/028/029/044/045/046/058/061.

**O. ROOT CAUSES:** Incomplete provenance, configuration semantics, partial hedge/protection status checks and missing integrated evidence.

**P. DEPENDENCIES:** #831 risk/day/filter changes, exact historical option/futures data, calendar, execution plan store, canonical journal/ledger, shared risk.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus partial hedge, partial option fill, lot rounding, orphan recovery and daily-bar lineage.

**OPERATIONAL VERDICT:** Unverified; local hedge/protection boundary defects require end-to-end verification.

**ECONOMIC VERDICT:** Insufficient independent authoritative economic evidence.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 11. Gamma-Unwind — Auto

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: Auto  
LIVE / SIMULATION / ADVISORY: Historical research scenario; live source contract is DTE-selected intraday only, not six authorized lanes  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact dated contract/expiry, underlying, OI and timestamped depth; October historical coverage incomplete, expired series missing.

**B. SIGNAL CORRECTNESS:** E1 ENTRY 4/4 versus alert-only tiers; closed-bar/tick causal identity and no stale signal; scenario is not independently proven signal lane.

**C. CONFIGURATION WORKFLOW:** Settings/hold selection and stop mode; distinguish research variants from live DTE routing, show explicit eligibility.

**D. ENTRY LOGIC:** DTE selects actual intraday/swing; verify both live allow/refusal. Candidate book risk/depth/spread/session checks; CV-04 final freshness gap.

**E. EXIT LOGIC:** Historical scenario exit TRAIL, not validated broker execution. Intraday real protection required; CV-17 tighter-stop size mismatch.

**F. BROKER EXECUTION:** Canonical order entry, fill resolution and uncertain acknowledgement; reconcile partial/terminal fills and actual broker stop without duplicate exit.

**G. RISK MANAGEMENT:** Fixed lots constrained by proposed candidate spread/risk envelope; approved risk policy and exact fee/margin not verified.

**H. BACKTEST ACCURACY:** Historical report uses one signal in six scenarios, 1% slippage each leg, INR60 fixed fee; no independent mode backtest or corrected replay.

**I. P&L RECONCILIATION:** Keyed additive P&L events exist; verify actual fill timestamp, fees, durable booking, residual exposure and shared account-loss completeness.

**J. OUT-OF-SAMPLE RESULTS:** October 21 historical report: one trade scenario net INR -530.4; same signal reused. Not independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward evidence for this scenario.

**L. ECONOMIC VALIDATION:** Single reused signal and incomplete data cannot establish expectancy; no economic promotion.

**M. USER EXPERIENCE:** Board and arm refusal reason parity; identify stale book, unsupported hold and stop quantity uncertainty.

**N. OPEN ISSUES:** CV-04/06/13/17/18/20; ARC-RCA-049/050/051/012.

**O. ROOT CAUSES:** Time-of-check/time-of-use quote freshness, incomplete quantity validation, missing dated market data and lane-specific evidence.

**P. DEPENDENCIES:** #833 candidate, exact date-effective master/option OI, session/calendar, quote adapter, canonical execution, protection and additive P&L.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus DTE selects actual intraday/swing; verify both live allow/refusal. Delay funding retrieval, vary book depth/spread, test partial fills and preserve tighter stop at exact remaining qty.

**OPERATIONAL VERDICT:** Unverified; actual live support limited by hold gate, not all research modes.

**ECONOMIC VERDICT:** Insufficient data; one scenario result is not an edge.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 12. Gamma-Unwind — Ultra-scalping

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: Ultra-scalping  
LIVE / SIMULATION / ADVISORY: Historical research scenario; live source contract is DTE-selected intraday only, not six authorized lanes  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact dated contract/expiry, underlying, OI and timestamped depth; October historical coverage incomplete, expired series missing.

**B. SIGNAL CORRECTNESS:** E1 ENTRY 4/4 versus alert-only tiers; closed-bar/tick causal identity and no stale signal; scenario is not independently proven signal lane.

**C. CONFIGURATION WORKFLOW:** Settings/hold selection and stop mode; distinguish research variants from live DTE routing, show explicit eligibility.

**D. ENTRY LOGIC:** No separately declared live ultra lane; prove capability or refusal. Candidate book risk/depth/spread/session checks; CV-04 final freshness gap.

**E. EXIT LOGIC:** Historical scenario exit SL, not validated broker execution. Intraday real protection required; CV-17 tighter-stop size mismatch.

**F. BROKER EXECUTION:** Canonical order entry, fill resolution and uncertain acknowledgement; reconcile partial/terminal fills and actual broker stop without duplicate exit.

**G. RISK MANAGEMENT:** Fixed lots constrained by proposed candidate spread/risk envelope; approved risk policy and exact fee/margin not verified.

**H. BACKTEST ACCURACY:** Historical report uses one signal in six scenarios, 1% slippage each leg, INR60 fixed fee; no independent mode backtest or corrected replay.

**I. P&L RECONCILIATION:** Keyed additive P&L events exist; verify actual fill timestamp, fees, durable booking, residual exposure and shared account-loss completeness.

**J. OUT-OF-SAMPLE RESULTS:** October 21 historical report: one trade scenario net INR -1362; same signal reused. Not independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward evidence for this scenario.

**L. ECONOMIC VALIDATION:** Single reused signal and incomplete data cannot establish expectancy; no economic promotion.

**M. USER EXPERIENCE:** Board and arm refusal reason parity; identify stale book, unsupported hold and stop quantity uncertainty.

**N. OPEN ISSUES:** CV-04/06/13/17/18/20; ARC-RCA-049/050/051/012.

**O. ROOT CAUSES:** Time-of-check/time-of-use quote freshness, incomplete quantity validation, missing dated market data and lane-specific evidence.

**P. DEPENDENCIES:** #833 candidate, exact date-effective master/option OI, session/calendar, quote adapter, canonical execution, protection and additive P&L.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus No separately declared live ultra lane; prove capability or refusal. Delay funding retrieval, vary book depth/spread, test partial fills and preserve tighter stop at exact remaining qty.

**OPERATIONAL VERDICT:** Unverified; actual live support limited by hold gate, not all research modes.

**ECONOMIC VERDICT:** Insufficient data; one scenario result is not an edge.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 13. Gamma-Unwind — Scalping

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: Scalping  
LIVE / SIMULATION / ADVISORY: Historical research scenario; live source contract is DTE-selected intraday only, not six authorized lanes  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact dated contract/expiry, underlying, OI and timestamped depth; October historical coverage incomplete, expired series missing.

**B. SIGNAL CORRECTNESS:** E1 ENTRY 4/4 versus alert-only tiers; closed-bar/tick causal identity and no stale signal; scenario is not independently proven signal lane.

**C. CONFIGURATION WORKFLOW:** Settings/hold selection and stop mode; distinguish research variants from live DTE routing, show explicit eligibility.

**D. ENTRY LOGIC:** No separately declared live scalp lane; prove capability or refusal. Candidate book risk/depth/spread/session checks; CV-04 final freshness gap.

**E. EXIT LOGIC:** Historical scenario exit SL, not validated broker execution. Intraday real protection required; CV-17 tighter-stop size mismatch.

**F. BROKER EXECUTION:** Canonical order entry, fill resolution and uncertain acknowledgement; reconcile partial/terminal fills and actual broker stop without duplicate exit.

**G. RISK MANAGEMENT:** Fixed lots constrained by proposed candidate spread/risk envelope; approved risk policy and exact fee/margin not verified.

**H. BACKTEST ACCURACY:** Historical report uses one signal in six scenarios, 1% slippage each leg, INR60 fixed fee; no independent mode backtest or corrected replay.

**I. P&L RECONCILIATION:** Keyed additive P&L events exist; verify actual fill timestamp, fees, durable booking, residual exposure and shared account-loss completeness.

**J. OUT-OF-SAMPLE RESULTS:** October 21 historical report: one trade scenario net INR -1362; same signal reused. Not independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward evidence for this scenario.

**L. ECONOMIC VALIDATION:** Single reused signal and incomplete data cannot establish expectancy; no economic promotion.

**M. USER EXPERIENCE:** Board and arm refusal reason parity; identify stale book, unsupported hold and stop quantity uncertainty.

**N. OPEN ISSUES:** CV-04/06/13/17/18/20; ARC-RCA-049/050/051/012.

**O. ROOT CAUSES:** Time-of-check/time-of-use quote freshness, incomplete quantity validation, missing dated market data and lane-specific evidence.

**P. DEPENDENCIES:** #833 candidate, exact date-effective master/option OI, session/calendar, quote adapter, canonical execution, protection and additive P&L.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus No separately declared live scalp lane; prove capability or refusal. Delay funding retrieval, vary book depth/spread, test partial fills and preserve tighter stop at exact remaining qty.

**OPERATIONAL VERDICT:** Unverified; actual live support limited by hold gate, not all research modes.

**ECONOMIC VERDICT:** Insufficient data; one scenario result is not an edge.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 14. Gamma-Unwind — Intraday

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: Intraday  
LIVE / SIMULATION / ADVISORY: Historical research scenario; live source contract is DTE-selected intraday only, not six authorized lanes  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact dated contract/expiry, underlying, OI and timestamped depth; October historical coverage incomplete, expired series missing.

**B. SIGNAL CORRECTNESS:** E1 ENTRY 4/4 versus alert-only tiers; closed-bar/tick causal identity and no stale signal; scenario is not independently proven signal lane.

**C. CONFIGURATION WORKFLOW:** Settings/hold selection and stop mode; distinguish research variants from live DTE routing, show explicit eligibility.

**D. ENTRY LOGIC:** DTE<=1, cutoff and broker/both protection; same-day exit. Candidate book risk/depth/spread/session checks; CV-04 final freshness gap.

**E. EXIT LOGIC:** Historical scenario exit SL, not validated broker execution. Intraday real protection required; CV-17 tighter-stop size mismatch.

**F. BROKER EXECUTION:** Canonical order entry, fill resolution and uncertain acknowledgement; reconcile partial/terminal fills and actual broker stop without duplicate exit.

**G. RISK MANAGEMENT:** Fixed lots constrained by proposed candidate spread/risk envelope; approved risk policy and exact fee/margin not verified.

**H. BACKTEST ACCURACY:** Historical report uses one signal in six scenarios, 1% slippage each leg, INR60 fixed fee; no independent mode backtest or corrected replay.

**I. P&L RECONCILIATION:** Keyed additive P&L events exist; verify actual fill timestamp, fees, durable booking, residual exposure and shared account-loss completeness.

**J. OUT-OF-SAMPLE RESULTS:** October 21 historical report: one trade scenario net INR -1362; same signal reused. Not independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward evidence for this scenario.

**L. ECONOMIC VALIDATION:** Single reused signal and incomplete data cannot establish expectancy; no economic promotion.

**M. USER EXPERIENCE:** Board and arm refusal reason parity; identify stale book, unsupported hold and stop quantity uncertainty.

**N. OPEN ISSUES:** CV-04/06/13/17/18/20; ARC-RCA-049/050/051/012.

**O. ROOT CAUSES:** Time-of-check/time-of-use quote freshness, incomplete quantity validation, missing dated market data and lane-specific evidence.

**P. DEPENDENCIES:** #833 candidate, exact date-effective master/option OI, session/calendar, quote adapter, canonical execution, protection and additive P&L.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus DTE<=1, cutoff and broker/both protection; same-day exit. Delay funding retrieval, vary book depth/spread, test partial fills and preserve tighter stop at exact remaining qty.

**OPERATIONAL VERDICT:** Unverified; actual live support limited by hold gate, not all research modes.

**ECONOMIC VERDICT:** Insufficient data; one scenario result is not an edge.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 15. Gamma-Unwind — Overnight

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: Overnight  
LIVE / SIMULATION / ADVISORY: Historical research scenario; live source contract is DTE-selected intraday only, not six authorized lanes  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact dated contract/expiry, underlying, OI and timestamped depth; October historical coverage incomplete, expired series missing.

**B. SIGNAL CORRECTNESS:** E1 ENTRY 4/4 versus alert-only tiers; closed-bar/tick causal identity and no stale signal; scenario is not independently proven signal lane.

**C. CONFIGURATION WORKFLOW:** Settings/hold selection and stop mode; distinguish research variants from live DTE routing, show explicit eligibility.

**D. ENTRY LOGIC:** No live overnight permission established; DTE-selected swing refused. Candidate book risk/depth/spread/session checks; CV-04 final freshness gap.

**E. EXIT LOGIC:** Historical scenario exit SESSION_LIMIT, not validated broker execution. Intraday real protection required; CV-17 tighter-stop size mismatch.

**F. BROKER EXECUTION:** Canonical order entry, fill resolution and uncertain acknowledgement; reconcile partial/terminal fills and actual broker stop without duplicate exit.

**G. RISK MANAGEMENT:** Fixed lots constrained by proposed candidate spread/risk envelope; approved risk policy and exact fee/margin not verified.

**H. BACKTEST ACCURACY:** Historical report uses one signal in six scenarios, 1% slippage each leg, INR60 fixed fee; no independent mode backtest or corrected replay.

**I. P&L RECONCILIATION:** Keyed additive P&L events exist; verify actual fill timestamp, fees, durable booking, residual exposure and shared account-loss completeness.

**J. OUT-OF-SAMPLE RESULTS:** October 21 historical report: one trade scenario net INR 3469.2; same signal reused. Not independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward evidence for this scenario.

**L. ECONOMIC VALIDATION:** Single reused signal and incomplete data cannot establish expectancy; no economic promotion.

**M. USER EXPERIENCE:** Board and arm refusal reason parity; identify stale book, unsupported hold and stop quantity uncertainty.

**N. OPEN ISSUES:** CV-04/06/13/17/18/20; ARC-RCA-049/050/051/012.

**O. ROOT CAUSES:** Time-of-check/time-of-use quote freshness, incomplete quantity validation, missing dated market data and lane-specific evidence.

**P. DEPENDENCIES:** #833 candidate, exact date-effective master/option OI, session/calendar, quote adapter, canonical execution, protection and additive P&L.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus No live overnight permission established; DTE-selected swing refused. Delay funding retrieval, vary book depth/spread, test partial fills and preserve tighter stop at exact remaining qty.

**OPERATIONAL VERDICT:** Unverified; actual live support limited by hold gate, not all research modes.

**ECONOMIC VERDICT:** Insufficient data; one scenario result is not an edge.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 16. Gamma-Unwind — Swing

STRATEGY: Gamma-Unwind  
STRATEGY ID: `gamma_move`  
MODE: Swing  
LIVE / SIMULATION / ADVISORY: Historical research scenario; live source contract is DTE-selected intraday only, not six authorized lanes  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact dated contract/expiry, underlying, OI and timestamped depth; October historical coverage incomplete, expired series missing.

**B. SIGNAL CORRECTNESS:** E1 ENTRY 4/4 versus alert-only tiers; closed-bar/tick causal identity and no stale signal; scenario is not independently proven signal lane.

**C. CONFIGURATION WORKFLOW:** Settings/hold selection and stop mode; distinguish research variants from live DTE routing, show explicit eligibility.

**D. ENTRY LOGIC:** DTE>1/unknown selects swing; live hold gate refuses missing pre-T1 broker stop. Candidate book risk/depth/spread/session checks; CV-04 final freshness gap.

**E. EXIT LOGIC:** Historical scenario exit TRAIL, not validated broker execution. Intraday real protection required; CV-17 tighter-stop size mismatch.

**F. BROKER EXECUTION:** Canonical order entry, fill resolution and uncertain acknowledgement; reconcile partial/terminal fills and actual broker stop without duplicate exit.

**G. RISK MANAGEMENT:** Fixed lots constrained by proposed candidate spread/risk envelope; approved risk policy and exact fee/margin not verified.

**H. BACKTEST ACCURACY:** Historical report uses one signal in six scenarios, 1% slippage each leg, INR60 fixed fee; no independent mode backtest or corrected replay.

**I. P&L RECONCILIATION:** Keyed additive P&L events exist; verify actual fill timestamp, fees, durable booking, residual exposure and shared account-loss completeness.

**J. OUT-OF-SAMPLE RESULTS:** October 21 historical report: one trade scenario net INR -530.4; same signal reused. Not independent OOS.

**K. FORWARD EVIDENCE:** No verified authoritative forward evidence for this scenario.

**L. ECONOMIC VALIDATION:** Single reused signal and incomplete data cannot establish expectancy; no economic promotion.

**M. USER EXPERIENCE:** Board and arm refusal reason parity; identify stale book, unsupported hold and stop quantity uncertainty.

**N. OPEN ISSUES:** CV-04/06/13/17/18/20; ARC-RCA-049/050/051/012.

**O. ROOT CAUSES:** Time-of-check/time-of-use quote freshness, incomplete quantity validation, missing dated market data and lane-specific evidence.

**P. DEPENDENCIES:** #833 candidate, exact date-effective master/option OI, session/calendar, quote adapter, canonical execution, protection and additive P&L.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus DTE>1/unknown selects swing; live hold gate refuses missing pre-T1 broker stop. Delay funding retrieval, vary book depth/spread, test partial fills and preserve tighter stop at exact remaining qty.

**OPERATIONAL VERDICT:** Unverified; actual live support limited by hold gate, not all research modes.

**ECONOMIC VERDICT:** Insufficient data; one scenario result is not an edge.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## 17. Price Rules — Manual / conditional plan

STRATEGY: Price Rules  
STRATEGY ID: `price_rules`  
MODE: Manual / conditional plan  
LIVE / SIMULATION / ADVISORY: Documented live-only long index CE/PE; no generic five horizons or sim execution  
CURRENT RUNTIME STATUS: UNKNOWN (authenticated runtime unavailable)  
LAST VERIFIED COMMIT: source inspected `861c05c1fcdf63112bfc9facca635c5bb11a5e6e`; no fully runtime-verified commit established.

**A. DATA QUALITY:** Exact NFO/BFO index contract, NRML, expiry/lot/tick, fresh watched price and contract bid/ask.

**B. SIGNAL CORRECTNESS:** Manual entry or comparator crossing; first observation seeds side, no repeat; operator rule not inherently alpha.

**C. CONFIGURATION WORKFLOW:** Draft/pause revision-bound editor candidate; stale/account/exposed edits refuse, save never arms. Confirm version and poll semantics.

**D. ENTRY LOGIC:** One-shot reviewed revision; fresh quote, ownership, funding and canonical risk; exact condition/cross and slippage bounds.

**E. EXIT LOGIC:** Confirmed first-fill stop/target, partial 25/50/75/100 owned exits, stop cancellation/replacement and terminal exposure checks.

**F. BROKER EXECUTION:** CV-14 raw stale status/price, CV-15 ignored ledger verdict, CV-16 revision churn; verify actual journal/store integration and GTT child evidence.

**G. RISK MANAGEMENT:** Exact allocated budget, whole lots, account MTM, fees and ownership; no unverified risk cap change.

**H. BACKTEST ACCURACY:** No equivalent corrected strategy replay verified; a trigger template does not define a universal trading hypothesis.

**I. P&L RECONCILIATION:** Separate canonical ledger net from gross history CSV; strict monotonic cumulative evidence and quarantine propagation.

**J. OUT-OF-SAMPLE RESULTS:** No comparable OOS evidence verified; user rule hypotheses must be specified individually.

**K. FORWARD EVIDENCE:** No authoritative forward performance sample verified.

**L. ECONOMIC VALIDATION:** Unknown by rule; operational correctness distinct from profitability.

**M. USER EXPERIENCE:** Draft/edit/arm/confirm/cancel/partial exit, visible uncertainty, stale revision and error diagnostics; no auto-arm.

**N. OPEN ISSUES:** CV-06/12/13/14/15/16/18/20; ARC-RCA-011/012/055.

**O. ROOT CAUSES:** Projection of older raw evidence despite durable journal disposition; ledger return not honored; revision semantics unresolved.

**P. DEPENDENCIES:** #833 editor and API, plan store, account lock, canonical journal, fill ledger, broker GTT, cost reconciliation.

**Q. VERIFICATION REQUIREMENTS:** Q0–Q6 plus manual and all four comparators, first-true behavior, duplicate cross, stale confirmation, edit ownership, partial exits, triggered-child quarantine, interrupted cancel/submit/restart.

**OPERATIONAL VERDICT:** Unverified; source-level editor implemented, projection defects reproduced in prior probes.

**ECONOMIC VERDICT:** No strategy-wide economic verdict; rule-specific evidence required.

**RELEASE READINESS:** NO-GO for audit sign-off; no authorization change.

**EVIDENCE GAPS:** exact-checkout tests, authenticated account/strategy config, genuine execution and corrected historical/forward evidence not verified.

## Scope exclusions and outstanding inventory

Adaptive Edge, Intraday Pack and Opening Volume Leaders: archived opt-in verified simulation only under release_scope, not active live originators; EMA Trend simulation-only; Navigator advisory. Other research-only capabilities remain excluded from active-mode detailed review, consistent with active-scope direction. Full discoverable archived/research-mode inventory remains a separate attachment requirement and is not claimed complete.

## Verdict and completion boundary

17 individually populated A–Q assessment records (5 ST, 5 SB, 6 GM research scenarios, 1 PR), 289 named A–Q fields. No record has passed G0–G9; no profitability or live-readiness assertion. The documents are assessment records, not evidence that all required checks ran. Full call graph, exact integrated regression, authenticated runtime/To-do readback, corrected data replay, archive/research inventory completeness, and independent approval remain unresolved. No trading code, settings, broker operations, merges or deployments in this documentation continuation.
