# Go-live checklist

Based on the trader QA of 31 Oct 2026. **GitHub snapshot (1 Nov 2026 IST):
PRs #370, #372, #373, #375, #376, #377 and #378 are merged; main was
`8e53730b23064dcde3b26fa7f966e0e1effa81e9` at verification.**
This is a historical GitHub source snapshot, NOT an approved release pin.
This snapshot is not a statement about what is running. Re-check main and
select a release SHA at execution time. PR #373 was merged despite queued
required CI jobs; do not interpret merge status as CI, deployment, or
operational acceptance. Historical QA test counts are not certification for
a later release SHA.

Do not enable live entries from a clean HTTP health check, matching frontend
and backend SHA, or an offline test run alone. Complete the operator checks
and record acceptance against the EXACT running release SHA.


## Owner-directed pre-public-release restoration TODO — 5 December 2026

Routine development delivery intentionally does not require the following certification
gates. Restore and validate them before public launch or real-money execution
authorization. This checklist is not evidence that any gate has passed.

- [ ] Fresh broker inventory, account authentication, flatness and open-order/GTT/automation reconciliation.
- [ ] Local managed positions and unresolved order-intent checks before backend restart.
- [ ] Durable global HALT and SAFE MODE proof before backend restart.
- [ ] Writable storage and durable write probe, capacity and recovery checks.
- [ ] Explicit deployment concurrency lock and contention/resume validation.
- [ ] Dependency and schema compatibility, migration and systemd unit-change preflight.
- [ ] Source identity, canonical ancestry, clean tracked checkout and untracked runtime-source checks.
- [ ] Exact backend/frontend/local/public release identity and health verification.
- [ ] Restore formal CI, regression tests, review, release evidence, backup and restore drills.
- [ ] Restore an owner-approved release window and complete public/live acceptance.

The development path does not activate live trading or alter runtime authorization.
Git conflict handling, systemd job serialization, atomic publisher operations and
normal command failures remain inherent execution mechanics, not certification.

## Pinned release receipt — 1 November 2026

GitHub independently resolves `sterling-rc-20261101-dc8afe1a` to
`dc8afe1aa0868d123a1ac9527fb4471e07908caa`, which includes PR #377.
This is the **operator-reported pinned release**; GitHub `main` was later at
`8e53730b23064dcde3b26fa7f966e0e1effa81e9`. Do **not** substitute
`main` for the pinned release without a new approved deployment.

A subsequent 1 Nov trader QA on the earlier `ead7933e` build reported
that stored SuperTrend configurations disabled `wire_risk_infra` and
that the drawdown breaker lost HALT state on restart; it also observed
broker equity in debit at that time. A risk-control source patch was
merged as PR #381 at `0dac350362c2b1fef9669878c732de7c17aa4731`
**after** the frozen `dc8afe1a` release. No claim is made that this
patch is deployed or certified. Keep new entries disabled, obtain fresh
broker equity and risk-configuration evidence, and do not automatically
upgrade the backend without a separately approved exact-SHA release.
The merged patch's durable-store failure behaviour must also be
reviewed for fail-closed semantics before live acceptance.

The operator reports backend and local/dev/public UI parity on `dc8afe1a`,
successful freeze as `sterling-rc-20261101-dc8afe1a`, a backed-up isolated
restore-check of 1,735,686 rows across two databases, clean checkout, and
Doctor failing only at the intentionally engaged kill switch. Those are
**operator-reported host observations**, not independently inspected log,
phone, broker, test or restore artifacts in this GitHub-only review.

Remaining release gates include completed exact-SHA CI, observed failure
drills, phone-confirmed alert delivery, second-device TV/Radio settings,
fresh Kite/broker checks, Simulation, independent G0–G9 acceptance, and
separately approved supervised live acceptance. **NO-GO remains in force**.
Track receipt references and unresolved checks at
[go-live evidence issue #380](https://github.com/nageshmadaram/sterling/issues/380).

## A. Deploy the fixes (outside market hours, broker flat)

- [ ] **A0. Resolve real CI failures and qualify the exact release SHA.**
      GitHub Actions runners have resumed actual execution on the draft
      checklist branch (1 Nov 2026). CI [41240004975](https://github.com/nageshmadaram/sterling/actions/runs/41240004975),
      Regression [41240005046](https://github.com/nageshmadaram/sterling/actions/runs/41240005046)
      and Snapback [41240004969](https://github.com/nageshmadaram/sterling/actions/runs/41240004969)
      **ran and FAILED**; this is no longer only a queued-runner/billing
      issue. Vitest had one outdated PCR styling expectation (draft PR #382
      contains a test-only correction); the Snapback harness had seven
      Freezegun/Pydantic schema failures; the Regression Gate reported
      32 failures and six errors, including unsafe outbound socket attempts
      during Simulation tests. Mobile Expo dependency validation and
      frontend API acceptance also failed. Triage the full logs, correct
      root causes, and run the required suites again. A prior billing
      warning does not prove a current billing block. Run required CI,
      Regression Gate, Snapback release gate and URL parity on the
      **approved exact final release SHA**, not just a different PR head.
      Record completed PASS jobs and any review findings. If any job fails,
      is cancelled, missing or not executed, block release certification.
- [ ] **A1. Confirm the broker is flat.** Open the Kite app and check that
      there are no open positions and no pending orders.
- [ ] **A2. Deploy the exact approved, immutable release SHA** if a new
      deployment is actually required. Do NOT automatically fast-forward a
      healthy, already-frozen checkout to moving `main`. The operator-reported
      1 Nov 2026 candidate `dc8afe1aa0868d123a1ac9527fb4471e07908caa`
      is behind newer GitHub `main` and must remain pinned until a distinct
      upgrade is approved. Preserve/park all uncommitted host work before any
      checkout update; never reset or discard trading state. If the approved
      SHA is already running, this is a **read-only verification** step.
- [ ] **A3. For a newly approved backend deployment only,** restart through
      its actual supervisor in a broker-flat/off-market window, preserving
      protections and state. This loads the corrected
      `STERLING_FAMILY_USER_ID=USR-0FD8F15C82` in `backend/.env`.
      Proof: `ps` shows a new backend PID, and
      `curl -s 127.0.0.1:8000/health` returns `"status":"ok"`.
      For an already verified `dc8afe1a` backend, do **not** restart it just
      to satisfy a checklist checkbox: record the existing PID/boot SHA and
      health instead. HTTP 200 alone is not authorization.
- [ ] **A4. Confirm the UI and backend run the same release.**
      `./sterling.sh status` shows `release_update_pending: false` and no
      `release_error`. The publisher refuses a UI newer than the backend.
- [ ] **A5. Record read-only release-parity evidence with the kill switch
      still engaged.** Pin the approved commit SHA in `PINNED_RELEASE_SHA`
      (40 hex characters), verify `git rev-parse HEAD` equals that SHA,
      then run:

      ```bash
      test "$(git rev-parse --verify HEAD)" = "$PINNED_RELEASE_SHA" || exit 1
      python3 scripts/sterling_release_audit.py --expected-ref "$PINNED_RELEASE_SHA"
      ```

      The pin must already be explicitly approved and must not be auto-set
      from the moving `main` branch. This parity check runs without
      `--doctor` and keeps the kill switch engaged.
      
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
      receive it on your phone. Do this **signed in as each user who owns a
      live Kite account** (today `USR-0FD8F15C82`): trade alerts are routed
      per user, and a system channel alone does not reach the trader.
      Proof: doctor `notification_channels ok` (it now fails while a live
      owner has no verified channel or Telegram trade alerts sit queued >15 min).
- [ ] **B1a. Restore the registered static egress IP.** Since 1 Nov 14:30 IST
      the host answers from `49.43.228.189`, not the registered
      `49.43.234.68`; doctor fails `deployment_identity` and `static_egress`
      and every entry is refused. Either get the registered IP back, or add
      the new IP to the Zerodha Kite developer app's static IP whitelist and
      then run `scripts/sterlingctl egress accept 49.43.228.189`.
- [ ] **B1b. Fund the broker account.** Kite equity read −₹6,342 on 1 Nov.
      Proof: doctor `broker_funds ok` (it reads Kite margins through the
      running service and fails below ₹25,000).
- [ ] **B1c. Revoke and replace the Telegram bot token** (BotFather →
      `/revoke`). It was written to `backend.log` between 30 Sep and 4 Oct,
      before log redaction existed; that rotated log was scrubbed on 1 Nov,
      but treat the token as exposed. Then, signed in as `admin`, open
      `/administration` → Telegram integrations → **System bot**, paste the
      new token and press **Test and save** (it saves only if Telegram accepts
      a confirmation message; no restart). If the same bot is used by a
      user's destination, select that user and use **Replace token or chat**,
      then **Send test**.
- [ ] **B2. Freeze once for the exact running and approved SHA,**
      not a historical tag or automatically advanced `main`. If that
      release is already frozen and its post-freeze restore has passed,
      **verify its existing tag, manifest, restore artifacts and SHA without
      needless refreezing**. A later code change needs a distinct release
      identity and fresh evidence. Verify the
      freeze resolves to the same backend, checkout and gateway commit
      established in A5. Confirm the working tree is clean, create an
      **immutable local Git tag on that exact SHA**, and set
      `STERLING_RELEASE_TAG` to that tag. `scripts/sterlingctl freeze --full-certification`
      refuses a missing/mismatched tag or dirty tree; it also requests a
      **fresh broker exposure snapshot**. Independently verify a broker-flat
      account with zero pending orders before freezing. If exposure is
      unreadable, not flat, or inconsistent, STOP even if the freeze command
      prints advisory/waived certification gates. A successful freeze is
      **not** a go-live authorization. Then run, in order:
      `scripts/sterlingctl backup`,
      `scripts/sterlingctl restore-check`,
      `scripts/sterlingctl verify`. Record exit codes, release tag/SHA,
      manifest and backup identity, checksums, and evidence timestamps.
      Only an isolated restore proof of PASSED for the selected SHA counts;
      a refused restore, mismatched freeze, or failed verify is a blocker.
- [ ] **B3. Execute and record the failure drills under controlled,
      non-live conditions.** `scripts/sterlingctl drills` is a **read-only
      report** of existing records; it does NOT execute the drills.
      The release registry declares **12 scenarios**:
      `power_loss`, `broker_disconnect`, `stale_feed`,
      `submit_ack_lost`, `partial_fill`, `missing_protection`,
      `disk_full`, `evidence_db_failure`,
      `restart_with_open_position`,
      `safe_mode_during_pending_entry`, `backup_corruption`,
      and `clock_anomaly`. Use the isolated drill harness/approved
      rehearsal environment; never inject disk faults, broker disconnects
      or process restarts into a production session with exposure.
      For each **actually observed** test, save a timestamped log/artifact
      and record it via
      `scripts/sterlingctl drills record KEY PASS OBSERVER "observed outcome" EVIDENCE_REF`.
      A PASS requires both observation and an evidence reference; do not
      create placeholder PASS records. Re-run `scripts/sterlingctl drills`;
      any FAIL or UNKNOWN keeps the drill gate blocked for this SHA.
- [ ] **B4. Run `scripts/sterlingctl doctor` and inspect each check.**
      No FAILED and no COULD NOT CHECK, apart from `execution_control_state`
      while the kill switch is intentionally engaged. Its nonzero
      process exit is expected in that state, **not** permission to ignore
      another failed check. Keep the kill switch engaged until C3 is
      explicitly authorized.

- [ ] **B5. Start the Snapback evidence experiment** if you want Snapback
      evidence: set `STERLING_EXPERIMENT_ID` and `STERLING_DATASET_START`, and
      freeze the Snapback settings you will trade. Until then `sterlingctl
      status` may show `reconciliation RECOVERY_REQUIRED (config_identity,
      dataset_start, evidence_meta)` and the evidence runner stays off.
      Verify the **current** status; do not assume those fields are the
      only possible recovery causes. Do not start the experiment by
      clearing safety flags or reusing evidence from a different SHA/config.
      Live exits must remain unaffected.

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
      strategy, lot limit and rollback authority. For a first pilot, D1
      (a full Simulation session) must be completed **before** C3 despite
      the checklist section order. The canonical G0–G9 release/account/
      deployment/strategy/config authority must be independently accepted;
      Doctor alone cannot grant new-entry permission. Verify `safe status`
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
| Canonical new-entry authority | Independent G0–G9 evidence where applicable; exact release/account/deployment/strategy/config, reviewer and expiry |
| Final release acceptance | Named independent approver, timestamp and explicit decision |

**Default decision: NO-GO.** An empty, missing, stale, inconsistent or
incomplete evidence field is not an implicit PASS. A new code release SHA
requires fresh applicable evidence. Keep SAFE_MODE on until the required
operator authorizations and verification gates are complete.
