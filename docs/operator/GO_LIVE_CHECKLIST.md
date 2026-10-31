# Go-live checklist

Based on the trader QA of 31 Oct 2026. **GitHub snapshot (1 Nov 2026 IST):
PRs #370, #372, #373, #375, #376 and #377 are merged; main was
`dc8afe1aa0868d123a1ac9527fb4471e07908caa` at verification.**
This snapshot is not a statement about what is running. Re-check main and
select a release SHA at execution time. PR #373 was merged despite queued
required CI jobs; do not interpret merge status as CI, deployment, or
operational acceptance. Historical QA test counts are not certification for
a later release SHA.

Do not enable live entries from a clean HTTP health check, matching frontend
and backend SHA, or an offline test run alone. Complete the operator checks
and record acceptance against the EXACT running release SHA.

## A. Deploy the fixes (outside market hours, broker flat)

- [ ] **A0. Restore GitHub Actions and qualify the exact release SHA.**
      On 1 Nov 2026 the PR #373 and #377 Actions jobs were still queued
      without completed passing results; the reported GitHub account
      billing/spending-limit problem needs an account owner to resolve
      (Settings → Billing & plans). Once runners start, run required CI,
      Regression Gate, Snapback release gate, and URL parity checks against
      the **selected final release commit**, not only the older PR head.
      Record completed PASS results and any review findings. If CI is
      unavailable or fails, block release certification. PR #373 has
      already been merged; there is no pending #373 merge to perform.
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
- [ ] **A5. Record read-only release-parity evidence with the kill switch
      still engaged.** Pin the approved commit SHA in `PINNED_RELEASE_SHA`
      (40 hex characters), verify `git rev-parse HEAD` equals that SHA,
      then run:
      
      ```bash
      python3 scripts/sterling_release_audit.py --expected-ref "$PINNED_RELEASE_SHA"
      ```
      
      Verify `runtime_parity: PASS`, and `checkout_sha`,
      `backend_sha`, `frontend_sha` all equal that pinned SHA. Nonzero
      exit blocks release parity. **Do not run `--doctor` as a mandatory
      pre-release parity PASS gate while the kill switch is engaged**:
      `--doctor` returns nonzero if Doctor reports its intentional
      `execution_control_state` failure. Collect Doctor evidence separately
      in B4 and rerun combined audit after any explicitly authorized C3.
      The audit cannot place orders, release the kill switch, or certify live
      trading. CI, restore, alerts, drills, flatness and live acceptance
      remain separate gates.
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
- [ ] **B2. Freeze the release for the exact running and approved SHA,**
      not a historical tag or automatically advanced `main`. Verify the
      freeze resolves to the same backend, checkout and gateway commit
      established in A5. Then run `scripts/sterlingctl backup` and
      `scripts/sterlingctl restore-check`. Proof: restore-check prints
      PASSED **for the selected SHA**; a refused restore-check or a
      mismatched freeze is a blocker.
- [ ] **B3. Record the failure drills** (`scripts/sterlingctl drills`): broker
      disconnect, backend restart mid-session, storage fault.
- [ ] **B4. Run `scripts/sterlingctl doctor` and inspect each check.**
      No FAILED and no COULD NOT CHECK, apart from `execution_control_state`
      while the kill switch is intentionally engaged. Its nonzero
      process exit is expected in that state, **not** permission to ignore
      another failed check. Keep the kill switch engaged until C3 is
      explicitly authorized.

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
- [ ] **C3. Release the kill switch only under explicit operator approval**
      for the specific supervised live-acceptance session or a separately
      certified production session. Prerequisites: exact-SHA deployment
      evidence A0-A6, required B checks, broker exposure review, a fresh
      Kite session, Doctor otherwise clean, and Simulation D1 completed
      for the first pilot. Record the owner, reason, timestamp, approved
      strategy, lot limit and rollback authority. Verify `safe status`
      shows `KILL SWITCH released` and the banner reads LIVE. **Neither
      this action nor a LIVE banner certifies general production authority.**
      Re-engage SAFE_MODE on any failed precondition or incident.
- [ ] **C4. After the close:** run `scripts/sterlingctl status` (flat),
      `scripts/sterlingctl report`, then backup and restore-check.

## D. Live acceptance

- [ ] **D1. One full session in Simulation** for the trading user. Simulation
      is now per user; it pauses with a banner if the owner's Kite session is
      down.
- [ ] **D2. With separate operator authorization for a controlled pilot,
      one supervised live session at the minimum lot** per intended strategy.
      If approval is absent, leave the kill switch engaged and mark this
      gate BLOCKED. Proof: `scripts/sterlingctl report` says
      `Usable as evidence: YES` and `kite_live_acceptance` passes for
      the pinned release SHA. Pilot authorization is not a blanket license
      for other strategies or routine production entries.
- [ ] **D3. Review the alert log** from D2: every entry, exit and protection
      alert arrived with what happened, whether trading is blocked, the
      positions affected and the next action. Record independent review
      and explicit final sign-off for the exact SHA before general live
      operation. Absence of sign-off means NO-GO.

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

## Release acceptance register (complete on the running host)

| Field | Required value/evidence |
|---|---|
| Approved release SHA | Exact 40-character commit SHA; never `latest` alone |
| Host/backend/gateway SHA | Same pinned SHA; A5 audit artifact |
| CI, Regression, Snapback and URL parity | Completed passing jobs for selected SHA; URLs/run IDs |
| Broker flatness and orders | Independently checked in Kite; timestamp/owner |
| Doctor (pre-authorization) | Every check captured; only kill-switch failure allowed |
| Alert delivery | At least one phone-received test and delivery log |
| Backup, restore and failure drills | Exact-SHA evidence, timestamp and outcomes |
| Cloudflare and second-device preferences | Current HTTPS endpoint + persistence round-trip; no secrets |
| Simulation | Full-session report for trading owner, exact SHA |
| Controlled live pilot | Separate approval, minimum lot, scoped strategy and report |
| Final release acceptance | Named independent approver, timestamp and explicit decision |

**Default decision: NO-GO.** An empty, missing, stale, inconsistent or
incomplete evidence field is not an implicit PASS. A new code release SHA
requires fresh applicable evidence. Keep SAFE_MODE on until the required
operator authorizations and verification gates are complete.
