# Go-live checklist

From the trader QA of 31 Oct 2026. Source remediations from PRs #370 and
#372 are merged; follow-up preference and release-compatibility hardening
is in draft PR #373 and is NOT deployed by merely updating GitHub. Historical
test counts in the QA report are not certification for a later release SHA.

Do not enable live entries from a clean HTTP health check, matching frontend
and backend SHA, or an offline test run alone. Complete the operator checks
and record acceptance against the EXACT running release SHA.

## A. Deploy the fixes (outside market hours, broker flat)

- [ ] **A0. Restore GitHub Actions.** Jobs are not starting: "recent account
      payments have failed or your spending limit needs to be increased"
      (Settings → Billing & plans). Then re-run CI on the PR and merge it.
- [ ] **A1. Confirm the broker is flat.** Open the Kite app and check that
      there are no open positions and no pending orders.
- [ ] **A2. Update the checkout that runs the backend to `main`.** Commit or
      park any work in progress in `/home/nageshmadaram/Sterling` first.
- [ ] **A3. Restart the backend** through its supervisor. This also loads the
      corrected `STERLING_FAMILY_USER_ID=USR-0FD8F15C82` in `backend/.env`.
      Proof: `ps` shows a new backend PID, and
      `curl -s 127.0.0.1:8000/health` returns `"status":"ok"`.
- [ ] **A4. Confirm the UI and backend run the same release.**
      `./sterling.sh status` shows `release_update_pending: false` and no
      `release_error`. The publisher refuses a UI newer than the backend.
- [ ] **A5. Record read-only release-parity evidence.** From the running
      Sterling checkout, run `python3 scripts/sterling_release_audit.py
      --doctor`. Verify `runtime_parity: PASS`, `checks.doctor: PASS`,
      and the backend, gateway build and checkout all equal the pinned
      release SHA. A nonzero exit is a blocker. This command never places
      orders, releases the kill switch, or certifies live trading; CI,
      restore, alerts, drills, broker exposure and acceptance still require
      separate evidence.
- [ ] **A6. Verify public/mobile endpoints after local parity.** Confirm the
      current HTTPS Cloudflare address from `./sterling.sh urls` serves the
      same `/sterling-build.json` SHA and that signed-in TV/Radio settings
      actually persist after refresh and a second-device reload. Do not
      reuse an expired Cloudflare URL or copy credentials into evidence.

## B. Before the first live session

- [ ] **B1. Set up at least one alert channel** under Settings → Alert channels
      (Telegram, phone web push, or an Apprise URL for email, Slack, Discord or
      ntfy; see [ALERTS.md](ALERTS.md)). Press **Send test notification** and
      receive it on your phone. Proof: doctor `notification_channels ok`.
- [ ] **B2. Freeze the release** for the deployed `main` SHA, then run
      `scripts/sterlingctl backup` and `scripts/sterlingctl restore-check`.
      Proof: restore-check prints PASSED. (Today it correctly refuses: the
      frozen release is `rc-20261021-a25dba38`, not the running code.)
- [ ] **B3. Record the failure drills** (`scripts/sterlingctl drills`): broker
      disconnect, backend restart mid-session, storage fault.
- [ ] **B4. Run `scripts/sterlingctl doctor`.** No FAILED and no COULD NOT
      CHECK, apart from `execution_control_state`, which stays FAILED until C3
      while the kill switch is on.

- [ ] **B5. Start the Snapback evidence experiment** if you want Snapback
      evidence: set `STERLING_EXPERIMENT_ID` and `STERLING_DATASET_START`, and
      freeze the Snapback settings you will trade. Until then `sterlingctl
      status` shows `reconciliation RECOVERY_REQUIRED (config_identity,
      dataset_start, evidence_meta)` and the evidence runner stays off. Live
      exits are unaffected.

## C. Every trading day

- [ ] **C1. Log in to Kite before 09:00 IST.** Kite resets tokens at about
      06:00, so a login from the night before does not count. Doctor
      `broker_session` now fails on an expired token.
- [ ] **C2. Run doctor and `scripts/sterling-safe-mode status`.** Both now
      report the kill switch with its reason, owner and time.
- [ ] **C3. Release the kill switch** (engaged 27 Oct 21:22 IST for a
      deployment) only when doctor is otherwise clean. Record your reason.
      Proof: `safe status` shows `KILL SWITCH released`, and the banner reads
      LIVE.
- [ ] **C4. After the close:** run `scripts/sterlingctl status` (flat),
      `scripts/sterlingctl report`, then backup and restore-check.

## D. Live acceptance

- [ ] **D1. One full session in Simulation** for the trading user. Simulation
      is now per user; it pauses with a banner if the owner's Kite session is
      down.
- [ ] **D2. One live session at the minimum lot**, per strategy you intend
      to run. Proof: `scripts/sterlingctl report` says `Usable as evidence: YES`
      and the `kite_live_acceptance` gate passes.
- [ ] **D3. Review the alert log** from D2: every entry, exit and protection
      alert arrived with what happened, whether trading is blocked, the
      positions affected and the next action.

## Defaults that changed in the fixes (know before trading)

| Setting | Now |
|---|---|
| Intraday flat time | 15:15 IST for every strategy; no new intraday entries from 15:00 |
| Daily-loss limit | Realized **plus** open MTM. Flatten-on-breach is off (opt-in) |
| Drawdown breaker | On by default; fed account equity; checked before sizing |
| Per-trade `risk_pct` | Capped at 2% |
| Order size | Capped at exchange freeze limits (NIFTY 1800, BANKNIFTY 900, SENSEX 1000…) |
| Price Rules | Fire on a **cross**; 2% slippage cap; unfilled entry cancelled after 10s |
| Live manual SELL | MARKET full exits only; LIMIT is refused with a reason |
| Live Modify / GTT | Read-only in Sterling; use Kite |
| SuperTrend spot lanes | Long-only (CE), now labelled on every lane |
| Storage fault | Engages SAFE_MODE with a CRITICAL alert; release by hand after the disk recovers |
