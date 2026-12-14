# StepUp Next Unified — implementation and validation handover

This is an isolated paper-research workflow, not live execution. No claim of positive expectancy or production readiness is made.

## Integrated paths

- StepUp Next → Unified scanner: dynamic broker catalog, editable selection, independent market and sector breadth, stock momentum/acceleration, six qualification policies, ranked watches and actual option-depth previews.
- Unified capture/replay: `backend/scripts/run_stepup_unified_research.py`; one shared frame stream across independent policy/cost budgets, later-quote fills, intent cancellation, full-premium cash constraints, signed underlying-return correlation, observed liquidation marks, and adaptive exits.
- Unified results: `backend/scripts/publish_stepup_unified_summary.py` prepares a read-only summary after exact replay; `/api/v1/stepup/unified-history` and the Unified results tab read operator-installed account-specific summaries.
- Daily research launcher: `backend/scripts/run_stepup_unified_daily.py`; explicitly authorized, pre-open only, account-scoped, isolated SQLite snapshot, nonblocking lock, immutable daily output, and optional no-overwrite publication.
- Multi-session comparison: `backend/scripts/compare_stepup_unified_sessions.py` reproduces each capture at the same source commit before comparing matched settings.
- Historical candle reconciliation is deferred. The capture program does not backfill missing option depth from candles.

## Prerequisites for subsequent real-data validation

1. Clean isolated checkout of the actual capture revision, installed backend dependencies, isolated state/database copy with authorized broker market-data credentials, and adequate writable disk space. Never transmit the database or access token in a report.
2. Set `STERLING_LIVE_EXECUTION=0`, `STERLING_ROOT`, `STERLING_STATE_ROOT`, `STERLING_DB_PATH` and `PYTHONPATH` to that isolated runtime. The capture DB must exist inside its research state root.
3. Supply an explicit research settings JSON: `limits` accepts capital, max_positions, per_position_cash_fraction, aggregate_cash_fraction, sector_cash_fraction, direction_cash_fraction, max_session_loss_fraction, max_signed_correlation, min_paired_returns. `friction` accepts premium_risk_fraction, max_spread_fraction and either slippage_bps or slippage_scenarios (a list of explicit per-side basis-point assumptions). These are experiment settings, not validated account risk recommendations.
4. Supply point-in-time classification if available. Missing or expired classification must not be invented. Validate the broker catalog, cross-venue identity mapping and data permissions before interpretation.
5. Use a new output directory for every session. Capture on a regular equity trading day; choose an explicit timezone-aware end no later than 15:30 IST.

## Command interfaces

From the isolated checkout, with its environment configured:

```bash
python -m scripts.run_stepup_unified_research capture --help
python -m scripts.run_stepup_unified_research replay --help
python -m scripts.publish_stepup_unified_summary --help
```

Capture requires --output, --settings, --end, --minimum-free-bytes and --authorized; optional --classification, --universe-config, --account-scope and --interval. Replay requires --capture and --output. Summary preparation requires --capture and --output and reproduces the report first. Run replay and summary preparation at the original clean source revision.

The operator installs the prepared summary into the server state directory at `data/stepup-unified/<account_scope>/<day>.json` only after verifying account identity. Do not replace existing evidence silently. The API never places orders or modifies history. The daily launcher implements optional publication; the units remain uninstalled until an operator enables them.

## Unattended capture configuration

Use a clean, pinned research worktree, not the updating runtime checkout. Configure
`/run/media/$USER/STERLING-CARD/SterlingWork/config/unified-research.json` (private permissions) with these fields:

- `authorized`: explicit true to authorize broker market-data access;
- `source_commit`: exact pinned checkout commit;
- `source_db`: absolute source SQLite path (read-only backup; outside research_root);
- `research_root`: dedicated owner-only directory with adequate storage;
- `account_scope`: exact 24-hex account scope; no ambiguous account selection;
- `settings`: absolute path to explicit research settings JSON;
- `minimum_free_bytes`: explicit positive storage reserve;
- `interval`: 15–25 seconds (15 recommended for this experimental rolling-window implementation);
- optional `classification`, `universe_config`, `publish_state_root` absolute paths.

Use a private systemd environment file `/run/media/$USER/STERLING-CARD/SterlingWork/config/unified-research.env`
with `STERLING_UNIFIED_PYTHON` pointing to the installed backend interpreter and
`PYTHONPATH` containing the pinned worktree backend and root. Supply the existing
authorized credential-decryption environment securely; do not copy credentials
into repository files or reports. The broker must already be logged in at capture
start; the scheduler never performs login or bypasses broker authorization.

Use `python -m scripts.run_stepup_unified_daily --config /absolute/config.json --check` with the pinned research environment and `STERLING_LIVE_EXECUTION=0` to validate setup without broker requests or DB writes. `bash scripts/install-stepup-unified-timer.sh --install-disabled` installs disabled user units after local permission and systemd syntax checks. It never enables the timer or starts capture. Configuration and authorized credential access must be supplied locally.

Coverage summaries now separate expected candidate observations, fresh underlyings, paired option contracts, ready market breadth, missing/invalid CE and PE depth, unresolved identities and sector mapping. Coverage thresholds remain research hypotheses. A low-coverage session is not evidence of zero opportunity.

Templates are under `ops/systemd/sterling-unified-research.{service,timer}`.
The timer schedules 09:10 IST on weekdays; the launcher rejects unverified calendar
years, skips holidays and nonregular sessions, and refuses late starts. Copying
and enabling units is an explicit local operator action, not part of deployment.
Interrupted captures remain intact. The `recover` subcommand can reconstruct
complete recorded frames into a partial-only report; it refuses truncated rows,
and the normal publication path rejects recovery reports.

Run `STERLING_PYTHON=/absolute/backend/python bash scripts/verify-stepup-unified.sh`
from the pinned checkout after installing the existing dependencies. The branch
CI performs source parsing, dependency install, imports, read-only route checks
and frontend build without accessing real market data. No synthetic market data
is used by these checks.

Baseline capture requests both nearest non-same-day CE/PE contracts for every
fresh, broker-discovered candidate, independently of policy watches; held and
pending contracts are retained. This is not whole-chain coverage. The collector
records actual response clocks and missing quotes. Paper selection considers the
full ranked list after economic and portfolio checks; the dashboard still shows
up to five watches.

For explicit research-setting sensitivity, use `python -m scripts.run_stepup_unified_research sensitivity --capture /absolute/capture --settings /absolute/alternate.json --output /new/alternative.json`. Original reproduction is required first. Only originally requested and recorded quotes are eligible; absent alternative strike requests are counted and unresolved results remain incomplete. This command does not optimize thresholds or establish out-of-sample performance.

For matched multi-session analysis, invoke
`python -m scripts.compare_stepup_unified_sessions --capture /absolute/session1/capture --capture /absolute/session2/capture --output /new/report.json`.
Every input is replayed before comparison; mismatched source, settings, account,
universe-selection policy, or collection interval are rejected. The output
explicitly labels coverage issues, unresolved positions and missing marks.
Daily capital is reset by design, so aggregated P&L is not compounding evidence.

## Acceptance and remaining verification

Run import/compile checks, focused backend tests, TypeScript checks, frontend build and a browser/API integration check before declaring the application ready. Verify real broker timestamp semantics, rate limits and coverage, data entitlement, identity/sector completeness, disk usage and cost schedule. Collect complete actual quote sessions; compare all policies on matched evidence and report unresolved positions and incomplete liquidation marks. Snapshot bid/ask paper fills are proxies, and intra-frame price excursions and actual queue/slippage cannot be observed. No claim that the selected thresholds are optimal, that correlation measures option covariance, or that losses are capped by stops. Real-data validation and independent approval remain separate from implementation.


## Original signal integration — 11 December 2026

The implementation baseline is the ZIP handover checkpoint
`9de9278a13cc53e7797a15400115ae63b52f67ec`. The earlier rejected branch
reconciliation and its capture changes are excluded. The default StepUp Next
Signals view requests `source=original` with Unified (up to five) or Sectoral
(up to two per sector). It uses the existing StepUp Next opening-seeded ticker
book with explicit broker-derived instrument types, separate books per
exchange-qualified listing, and a bounded passive account-scoped ticker queue.
The rolling snapshot book supplies independent context only; its experimental
signal generator is retained under Research tools. Existing historical
fixed-universe views and their semantics remain unchanged.

The original scanner requires genuine opening observations and full-mode
ticker entitlement. Open its Signals view before the regular session;
browser-driven context collection and ticker queue draining are not an
independent headless service. A missing opening, overflow, stale observation,
unknown sector or uncalibrated index is not replaced by inferred data.
Option bid/ask previews are read-only; underlying levels are not option prices.
Universe configuration writes now serialize revision comparison and update in
one SQLite transaction. Actual account/identity metadata must still be verified.

New capture defaults to `--signal-source original`, uses
`stepup-unified-original-ticker-v1`, and requires explicit authorization,
pre-open enrollment and the original isolated DB/state configuration. The
collector additionally opens a read-only market-data ticker connection
(no order callback); verify entitlement, socket capacity and rate budgets before
enabling. It records original tick events at the underlying and option receipt
boundaries with the existing REST snapshots, including missing observations.
The experimental V4 schema remains available via
`--signal-source experimental`; replay uses the original pinned revision.
Daily config accepts `signal_source` (default original). Original paper
comparison uses seven independent lanes, with matching Unified/market top-five
and Sectoral top-two limits; all lanes retain identical explicit budget,
friction and protection settings. Stock is the original watch control.
Report coverage and schema are explicit; cross-source comparisons are rejected.
A disconnected ticker or missed opening is incomplete evidence, not proof of
zero opportunity. Paper fills remain observed bid/ask proxies.

Verification: use `scripts/verify-stepup-unified.sh` on the exact clean source
revision. The added focused structural checks use no market price fixtures.
Do not infer success from the baseline CI result. Host build, authenticated
browser acceptance, capture cadence, cross-process write contention, ticker
opening/connection behavior, socket capacity, and actual CE/PE depth are
unverified until executed. No scheduler activation, live execution or
deployment is authorized by these changes. Historical reconciliation and
profitability tuning remain deferred. Research reports stay in Research tools.



### Continuous original scanner follow-up

The application lifespan now starts a read-only context supervisor and an
independent bounded ticker-drain worker. Both share the authenticated scanner
state; no browser is needed for pre-open enrollment or underlying observations.
Option previews remain on demand. Regular calendar/session checks and account
login identity gate enrollment; subscriptions are released on logout, session
end and shutdown. Shared scanner calls are paced at least 1.1 seconds apart
per scope, with a 60-second local cooldown on reported rate limits. This is
not a cross-process or whole-broker rate-budget guarantee. A conservative
3,000-token local socket budget prevents new scanner subscriptions from
exceeding that configured bound; actual broker entitlement is unverified.

Kite binary FULL ticks have integer epoch-second timestamps. The shared
dynamic adapter converts the actual source clocks to ISO before invoking the
original parser; it does not invent missing clocks or prices. Disconnection,
overflow, missing opening and changed identity remain explicit blockers.
Original ticker books survive candidate configuration edits only for unchanged
listing identities in the same account/login/session, with the pending queue
and interruption status retained. Restart without the genuine opening path
remains fail-closed. No automatic restoration of active trading state from
candle proxies, partial tape, or historical watch records is permitted.
No new persistent raw tick archive was enabled (storage and capture
authorization are separate). Full restart recovery needs genuinely complete,
durable evidence and is not claimed.

Final response validation rechecks the active account, current session,
ticker path, ranking membership, and option quote age after asynchronous
broker calls, including failure paths. The original paper capture tracks
actual stream interruptions as incomplete evidence. Structural checks cover
clock translation, no future receipt use, disconnect handling, unchanged
listing identity retention and rate-limit cooldown. These are software tests,
not market-performance tests. Previous local verification and CI pass apply
to 9d8162c only; verify the current exact revision separately.



### P0 presentation and cross-process quote coordination

The normal StepUp Next tabs now expose Signals, Universe and History.
Universe settings/classification import no longer require the experimental
scanner. Both scanner query families are invalidated after settings updates.
History fetches independently when the legacy poll is disabled. Qualified
watches render as responsive cards with explicit original underlying entry,
stop and target; separately observed option strike/expiry/lot/bid/ask and
modeled costs are never relabelled as underlying levels or actual fills.
The five-second UI refresh is not a five-second broker context refresh;
the shared context book retains its 15-second cadence. Actual browser
geometry and authenticated account behavior still require acceptance.

The StepUp Next scanner and isolated capture process now use a per-account
kernel file lock and shared monotonic request clock under the private
`/run/user/<uid>/sterling-stepup-quotes` directory. Both processes must use
the same OS user and account scope. Quote requests are serialized and start
at least 1.1 seconds apart, with a shared 60-second cooldown on reported 429s.
The lock releases on process exit; an unavailable or unsafe runtime directory
or lock contention fails closed. Only a tiny timing record is written, not
raw prices. Other strategies, different OS users/hosts and external broker
clients are outside this coordination contract. Genuine request cadence and
broker entitlement remain unverified. The original API's nested qualification
and sector watches are source-consistent rather than experimental projections.

Prior exact-revision CI `48817957312` passed on
`a7f266cf5140df0496ad822d6b324b729b1d8255`. New structural tests cover the
shared lock using temporary files and no fabricated market prices. Updated
CI and actual runtime are separate acceptance steps. No persistent market
archive, full restart recovery, market performance, deployment or live
execution is claimed.


### Operational follow-up: observed history and runtime acceptance

The normal History tab now reads the authenticated original Unified/Sectoral
observation endpoint. The headless worker persists first observed qualified
underlying watches, deduplicated by session, login generation, mode, economic
identity, actual broker token and ladder transition. This is a historical
qualification ledger, NOT a full tick tape, fill ledger or profitability
record. Historical rows are never actionable or restored into the current
ladder. The older fixed-universe ticker/minute history remains accessible under
Research tools. A crash or missing opening still blocks active qualification
until there is a complete new session; actual missed ticks cannot be recovered
from a summary. Observations occurring between headless evaluation cycles may
not be recorded. Disk errors and caps are explicit; absence is not evidence of
zero opportunities.

The private per-account observed-history directory is under the configured
state root's data directory. Each session is limited to 2 MiB and 2,048 records;
files older than seven calendar days are pruned on a successful write in that
scope. Writes require a 512 MiB remaining-space reserve plus the file budget,
use a kernel lock and atomic replacement, and never store credentials. This
small history store does not authorize the full research capture archive.
The authenticated API exposes the startup-frozen runtime revision, evaluation
time, supervisor heartbeat, latest underlying context receipt, batch duration,
and history-write status for operator acceptance. A fixed interval is not
evidence that real full-universe capture meets that cadence.

The isolated research collector now validates the resolved database module
path and initializes only the designated isolated copy. In the absence of
explicit overrides it freezes the account's saved universe and classification
from that copy, not a different default universe. Origins and missing or
expired classification are recorded in the manifest. It still requires actual
broker authorization and verified pre-open login. The headless scanner now
uses the existing database availability method; direct pre-open enrollment
and unavailable-database behavior are covered by structural checks. No market
prices or outcomes are synthesized by those checks.

Runtime acceptance remains separate from CI. On the actual authorized running
release, verify the authenticated original scanner response for the intended
startup source revision, recent headless heartbeat and context timestamps,
opening coverage, no order authority, account scope, genuine depth and
observed request cadence. Check both modes and History/Universe on the actual
browser. Check scheduler state and local private configuration independently.
Do not enable capture or live orders merely to pass a source check.


### Integrated scanner and original exit boundary

The final original scanner response now recomputes breadth coverage from
current eligible context observations, without advancing the underlying
receipt clock. Quote preview selection is indexed once per refresh. If the
current genuine underlying spot would select a different option contract,
the previous contract depth is withheld as OPTION_SELECTION_CHANGED.
Requested listing count is separate from actual observed listing count.
The focused structural checks exercise the nonempty original scanner path
in all three modes with no market observations, and a changed-account veto.
These are not market backtests.

Original-source qualification now requires a pending original recorded
transition. A previously resolved or unrecorded transition cannot be
presented as a fresh opportunity. Paper comparison lanes use the original
ticker spot for contract selection when eligible; the independent stock
control does not require a fresh context snapshot merely to select a pair.
The original transition's recorded stop/target/gap outcome drives the
underlying exit intent, instead of the experimental adaptive underlying
trailing rule. Original outcomes are not option fills: a later observed
executable-size bid is still required. Common premium protection, portfolio
constraints and session risk/time exits remain explicit research overlays
applied identically across lanes. The report and comparison signature label
these models. The completed PHP strategy and experimental adaptive model
are unchanged. Interrupted ticker batches are retained as evidence but not
processed as a continuous ladder path. No historical comparison has been
rerun or promoted. Actual market verification remains required.

Before writing a capture frame, the collector now checks remaining disk
space against the actual encoded frame size plus the configured reserve,
rather than checking the reserve only before broker requests. This reduces
the risk of a large observation batch consuming the reserved storage; it
does not guarantee storage availability against unrelated concurrent
writers. No incomplete capture is relabelled as a completed session.


### Passive authenticated runtime evidence

Signals > Runtime verification reads the new GET /stepup/next-runtime-status
endpoint only while the disclosure is open. It does not call the instrument
catalog, request quotes, process queued ticks, create market observations,
enable a timer or invoke order routes. It reports startup-frozen backend
commit, IST check/session time, market phase, active account eligibility,
worker enrollment and last completed worker cycle, ticker status, expected
tokens, opening/invalid counts, queue/overflow, latest context receipt and
batch span, and history-write status. The report contains no owner/account
identifier, credentials, market prices or P&L. A foreign or changed account
receives no worker details. Copy runtime evidence exports the diagnostic JSON
only. A connected ticker or installed source revision is not evidence of
complete market coverage; regular-session observations and actual elapsed
receipt intervals still need independent acceptance. Outside the regular
session the worker may legitimately be unenrolled.

For initial local triage use only read-only service, checkout, storage and
health checks. Do not run another npm install, create another worktree,
enable the research timer, or change live-execution state solely for this
check. Latest source CI is necessary but not sufficient for release/runtime
acceptance; the previous exact commit 447f1cd67cf6ea031e5b690989c6c4b2fdcd3709
passed CI 48823494907. Runtime evidence from an older deployed commit does not
validate this branch. Verify the intended runtime release before collecting
any actual-session evidence.

### Opt-in premium entry challenger

The default paper strategy remains unchanged. An explicitly configured
`friction.premium_entry_filter` in alternative replay settings enables an
independent comparison using the existing `sensitivity` command and the
same recorded market observations, source revision, capital and costs.
Do not change other settings in that comparison.

The filter requires exactly six fields: integer `window_seconds`,
`min_span_seconds`, `max_gap_seconds`, `min_samples`, and positive finite
fractions `min_move_fraction` and `max_extension_fraction`. The minimum
move must be less than the maximum extension. No default values or
profitability claims are provided. Freeze the settings before evaluation.
Both bid and ask must confirm the minimum move from the oldest retained
observation, neither may decline from the preceding observation, and
the current ask must not exceed the specified extension from the observed
window low. Identical source timestamps are not fresh observations; invalid
or missing depth, changed contract identities and excessive gaps break
continuity. Exact observed contract history is required again at the later
entry proxy. This is a hypothesis about premium momentum and exhaustion,
not a validated predictor. It does not change protection or exit rules.

The output records the explicit filter settings and separate CE/PE rejection
reasons. Pending filter cancellations are counted with a PENDING: prefix.
Candidate-frame counts are not unique trades. The sensitivity report is
research-only and missing alternative contract observations remain missing.
Use a new capture at the pinned source revision, reproduce the baseline,
then replay with only this opt-in filter enabled. Do not present a replay
on the same sessions as independent out-of-sample validation.

### Opt-in observed premium variation trailing challenger

The existing fixed 1R activation / 0.5R distance guard remains the default.
For a new baseline capture at this revision, the sensitivity replay can
change only `friction.premium_trailing` to an explicit six-field object:
`activation_r`, `min_distance_r`, `max_distance_r`,
`variation_multiplier`, integer `min_changes` and integer
`max_gap_seconds`. No optimized settings are asserted or supplied.
The initial premium risk fraction and all other inputs remain common.

The challenger estimates recent sampled net-liquidation variation as the
median absolute successive change divided by the original risk budget.
The trailing distance is that measure times the multiplier, bounded by the
explicit minimum and maximum distances. An existing stop is evaluated
before tightening; tightening occurs only at a new observed high with
enough continuous observations and sufficient activation profit.
A committed stop never loosens, including after missing depth or a long
gap. No intervening highs, guaranteed fills, or annualized volatility are
inferred. The original underlying stop/target, portfolio and time exits
continue to apply, so this is a premium overlay comparison only.

Each closed challenger trade records its final committed stop, initial
risk, observed guard peak, stage, last distance and tightening count.
Compare costed net expectancy, sampled MFE/MAE, profit giveback, drawdown
and exit delay with the exact baseline. Insufficient samples can delay
trailing, and a wider distance may increase giveback; the hypothesis
requires independent future sessions before any promotion. The same
configuration must be frozen before replay comparisons. Do not combine
this filter with premium entry changes in the first ablation.

### Opt-in original target extension challenger

For an original-source baseline capture at this revision, sensitivity replay
may change only `friction.target_extension` to an explicit five-field object:
`min_net_profit_r`, integer `min_rising_changes`, integer
`max_gap_seconds`, integer `max_extension_seconds`, and
`lock_profit_fraction` (strictly between zero and one). The baseline never
extends targets. No optimized values are supplied. Experimental snapshot
source is rejected for this overlay.

The original recorded TARGET_OBSERVED event remains unchanged. A position
may extend once, at its first target handling frame, only with a fresh
executable-size bid whose source timestamp is not earlier than the recorded
target receipt; sustained strictly increasing sampled net liquidation,
positive net profit relative to initial risk, a fresh underlying at or
beyond its actual observed target-hit price, and no breach of its existing
premium stop. A missing or duplicate bid resets the momentum evidence.
If the target frame fails any criterion, retain the original exit.

An extended position keeps a nondecreasing committed premium floor at
least equal to the prior guard stop and the configured fraction of net
profit at the extension decision. Exit on missing fresh depth, loss of
underlying continuity, retracement beyond the recorded target-hit price,
breach of the premium floor or the explicit duration cap (at most 300
seconds). The ordinary premium guard, session stop and time exit remain
in force; the extension cannot cancel an existing exit intent. Later
observed bid is still required for the paper liquidation proxy. The floor
is not a fill guarantee. Record acceptance/rejection events and closed
trade evidence; retain unresolved positions in ordinary coverage counts.

Evaluate this overlay alone before combining with entry or adaptive
trailing experiments. The comparison is portfolio-level: longer holds
can block other opportunities. No out-of-sample advantage is established.

### Matched opportunity attribution

Sensitivity replay now adds `matched_opportunity_analysis` when exactly
one of the three opt-in overlays changes and all other settings, including
capital and costs, remain identical. Original report reproduction and
capture/manifest identity are required. Each policy and slippage lane
matches economic identity and original ladder transition within the same
session. It separately reports both closed, baseline-only closed,
challenger-only closed, and unresolved positions, including actual
observed paper net values, contract/quantity matching and rejection
reasons. One rejection evidence event per signal/side/reason is retained
alongside existing candidate-frame counters.

A missing trade is not assigned a hypothetical P&L of zero; zero in a
group sum denotes no realized paper contribution from that lane, not a
counterfactual trade outcome. Group sums reconcile to the closed portfolio
net difference. An unresolved position is not classified as a missed
trade. Reasons are observed blockers, not proof of sole causation.
Portfolio interactions and missing alternative quote requests can affect
results. Coverage problems remain explicit and all outputs are descriptive
only, not a promotion gate. No extra broker requests or synthetic prices.

The matched attribution also checks every non-friction setting and reports
maximum observed capture gap and unavailable sector classification. The
focused source verification workflow includes configuration and overlay
isolation invariants only; those checks do not establish market performance.

### Managed SD research integration

The managed service uses the verified card launcher and private SD configuration.
Set STERLING_UNIFIED_SOURCE_ROOT to a pinned checkout and STERLING_UNIFIED_PYTHON
to the installed card-backed interpreter. The launcher --check accepts an
explicit false authorization for offline checks; scheduled capture requires
true. Original-source capture requires subscription/mode frames sent before
09:15 IST, not exchange acknowledgment or proof of an opening tick. Existing
installed units, pinned captures and configurations are not overwritten by
publishing source. Preserve the operator-verified scheduler configuration.


### Frozen one-shot Unified ablation

The SD-card offline coordinator uses the exact original pinned checkout and
interpreter, even if the production checkout has advanced. Before 09:10 IST
on the named session, freeze an explicit baseline settings file and a JSON
object with all three explicit overlay configurations (no defaults or tuning).
Use the following command shape with real private paths:

```bash
bash scripts/run-stepup-unified-batch-on-card.sh --source-root /absolute/pin --python /absolute/card/python freeze --day YYYY-MM-DD --baseline /absolute/settings.json --overlays /absolute/overlays.json --output /private/new-plan.json
bash scripts/run-stepup-unified-batch-on-card.sh --source-root /absolute/pin --python /absolute/card/python run --capture /absolute/completed/capture --plan /private/new-plan.json --output /private/new-comparison-directory
```

The plan must match the actual captured date, source and baseline. Each
alternative changes only one overlay and uses the existing sensitivity CLI.
The coordinator retains exact baseline reproduction, complete alternative
reports and a final Unified-only comparison.json across all configured cost
lanes. The index is written only after all three comparisons and input digest
checks succeed. Partial results remain private and are never promoted. No
broker calls, changes to scheduler, trading authorization, or actual fill
claims. The local freeze time is operator-clock evidence, not a third-party
attestation. Real market performance and independent validation remain pending.


### Provisionally adopted combined Unified paper observer

Owner-directed provisional adoption combines the three frozen challenger
settings in a separate prospective Unified-only paper lane. The observer
reads complete recorded frames from the authorized baseline capture at the
exact original source revision, with zero additional quote requests. It
preserves the original control, its scheduler, and single-overlay ablations.
This is a local research observer, not a change to the existing app's raw
signal selector or a broker order system. The separate private status file
records frames, observation lag, closed paper net, pending/open positions,
missing marks, rejection counts and alternate contracts not requested by the
control. It does not assume quotes for those contracts. Finalization requires
the completed baseline digest; incomplete captures remain partial evidence.
Use the managed card wrapper with --config, --plan, --plan-sha256 and a new
private --output directory outside the research capture root. Start on the
named market session before 09:30. No live-entry authorization or other
strategy changes. The combined lane is a provisional research hypothesis,
not a demonstrated improvement; monitor coverage and retain the independent
control. Authenticated UI integration and actual market validation are separate.

Observer status refreshes at least every five seconds during ordinary input waits, labels pre-open waiting and input older than 30 seconds, and records its own check time. These are monitoring thresholds, not signal parameters. No market state is advanced by a heartbeat. Final report size is checked against the SD reserve before writing.


### Adopted manual Unified signal generation

The original authenticated scanner now evaluates the three adopted overlays
in its Unified-only real-time option signal lane. The separate original
underlying qualification watches remain labelled as such. Headless polling
requests current top-five option depth plus outstanding signal contracts via
the existing account quote gate. Private account-scope settings are required
in state data/stepup-unified-manual/<scope>.json; no fallback to guessed
capital or costs. The one displayed cost lane uses the highest already
configured slippage scenario if multiple were frozen. Entry/exit lifecycle
and net protection are modeled for manual signal interpretation, never actual
broker positions or automatic orders. Missing or stale inputs block display.
In-memory signal lifecycle does not survive process restart; no historical
reconstruction or actual fill assumption. Research capture/observer remain
separate and unchanged. The additional targeted option requests may affect
shared request cadence; verify actual market coverage before relying on it.


### Unified session history (single date and date ranges)

The dynamic observed archive was introduced after the 11 December 2026
market session. Absence of earlier files is not evidence of no signals.
Both authenticated and headless original scanner calls now save the same
qualification observations before later option requests. Adopted Unified
lifecycle events have a separate durable SD-card archive; they are historical
modeled signals, not broker fills or restorable positions. Date ranges page
calendar days in groups of seven, with missing observations represented by
null counts rather than zero. Today's recorded history remains separate from
fresh live signals. For older sessions, the explicitly selected retained
original-source tape view returns only previously emitted legacy qualification
records; never equate them with Unified eligibility. Full historical Unified
backfill requires the original point-in-time context/ticker captures and
source; it must not substitute today's universe or fabricated observations.

### Full-universe manual candidate evaluation and rank ablation

The manual original Unified lane now evaluates every ranked qualified
underlying, rather than limiting option depth requests to five. Top five
remains the display highlight and frozen original paper comparator. Existing
held and pending contracts are requested first; broker requests are bounded
to 500 contracts each and use the existing account quote gate. Missing or
stale depth stays unavailable; the later same-transition/contract recheck,
premium entry filter, spread/cost limits and portfolio protection are
unchanged. The change increases potential quote workload and may reduce
freshness if the broker cannot support it; verify real cadence and coverage.

The existing read-only Runtime verification panel shows the last completed
underlying evaluation, discovered/selected/unique candidate counts, actual
observations, reference and classification coverage, gate reasons and
genuine ticker ingress counts. Pre-open configuration validation does not
initialize the modeled lifecycle. Ticker subscription transport failure is
retryable and never interpreted as enrollment. A parsed event is not proof
of opening initialization. Closed market observations are not zero signals.

For a **new completed original-source capture** pinned to source that
contains this command, keep the default top-five baseline and run, using
that exact pinned interpreter and source:

```bash
STERLING_LIVE_EXECUTION=0 python -m scripts.run_stepup_unified_research rank-compare --capture /absolute/completed/capture --output /private/new-rank-comparison.json
```

The command reproduces the original report and changes only
`friction.unified_rank_limit` to `"all"` in an alternative replay. The
result includes matched opportunity attribution across identical capital,
costs and observed frames. Missing alternative contract requests, incomplete
liquidation and coverage failures remain explicit. No automatic settings
promotion, broker calls or order execution. This command cannot make an older
capture pin execute newer logic or turn legacy quote-only observations into
original ticker evidence.

A PHP performance comparison requires contemporaneous matched reference
and original Unified captures and a common instrument/contract universe and
cost model; the 10 December legacy quote-only tape cannot establish the
current Unified policy's performance. No comparison result has been measured.
No GitHub CI trigger is required for this development work.

### Unified historical qualification recovery (P0)

Unified single-date and date-range history no longer falls back to the fixed
42-symbol original ticker/minute endpoint. Recorded live qualifications,
recorded modeled option entries and reconstructed original-source Unified
qualifications are distinct sources. Legacy ticker/minute history remains
in the separate Settings research tool.

A completed original-source Unified capture can be recovered offline with
the capture's exact clean source pin, original instrument master,
classification and market observations. The exporter uses every qualified
rank before option selection, regardless of the paper comparator's top-five
setting. It must reproduce the frozen report exactly. Missing opening,
classification, quote and session coverage are shown as limitations. There
is no current-day universe substitution, synthetic ticker generation or
fabricated option exit.

For a newer capture pin containing the exporter:

```bash
STERLING_LIVE_EXECUTION=0 PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0 \
  PYTHONPATH=/absolute/pin/backend:/absolute/pin \
  /absolute/card/python -B -m scripts.export_stepup_unified_reconstructed_history \
  --capture /absolute/completed/capture \
  --output /private/new-reconstructed-history.json \
  --minimum-free-bytes 2147483648 \
  --publish-state-root /absolute/authorized/sterling/state
```

For an older compatible original-source capture pin, use the same environment
and pinned interpreter, but execute the absolute path to the exporter from
the new checkout instead of the module form. It reuses the old pinned engine
and verifies a second exact replay. If the old pin lacks the necessary
original qualification interface, recovery fails rather than inferring
missing rows. Publication is optional, account-scoped, exclusive and requires
the storage reserve. The daily launcher exports this evidence automatically
after a completed original capture when running the new pin; publication
requires the already authorized publish-state-root setting. An older
installed research timer does not automatically adopt a new source pin.

The 10 December legacy 42-instrument quote-only tape cannot establish
historical full-universe Unified qualification. No exact reconstruction of
that date or real-world profitability is claimed.

## Daily readiness and independent PHP evidence

After the routine deployment, the operator can explicitly repin the existing
daily research service using:

```sh
bash scripts/sync-stepup-unified-research-on-card.sh
```

Optional `--php-reference-authorized` confirms automated access to the
external PHP source is permitted. It enables a bounded source-only collector
running beside the original capture, with no extra Kite quote requests.
It preserves receipt clocks, parsed observations and deduplicated raw HTML,
stops on source access/layout restrictions, and never feeds the trading
strategy. Output is in the daily attempt's `php-reference/` directory.
A causal join to genuine reconstructed history produces
`php-observation-overlap.json`. This describes common-instrument valid
observed transitions, not a matched option lifecycle or comparative net P&L.

Optional `--adopted-day YYYY-MM-DD` re-freezes existing account-scoped manual
overlay settings before the requested session; it requires identical
non-overlay baseline settings, a clean exact source pin and validated
overlays. It arms a replacement observer before stopping an obsolete inactive
same-day observer timer. Missing or conflicting settings fail closed; no
new strategy parameters are inferred. Old pins, plans, and configuration
backups are preserved.

A completed capture is retained even if summary generation/publication,
reconstruction, ranking or authorized PHP processing fails. The independent
steps are attempted and their failures are separately visible in systemd.
No historical data, fill or profitability is fabricated. The all-rank replay
uses the same captured candidate pairs; unobserved alternate held/pending
contracts remain missing. The daily pipeline additionally attempts `php-common-paper-comparison.json`
using the exact pinned original tape, verified original report reproduction,
causally observed PHP transitions, and unambiguous common exchange-qualified
instruments. Both lanes use the same top-five remaining reward/risk ranking,
sampled underlying stop/target policy, original request-selected option pairs,
portfolio limits, spread, slippage and statutory costs. The comparison is
separate from the original full-universe production strategy and original
intraday ticker-exit model. Missing alternate held/pending quotes, incomplete
reference coverage, missing marks or unresolved positions invalidate complete
net delta; closed-only net delta remains explicitly descriptive. It does not
claim actual fills or out-of-sample profitability.

New original-source captures also record `opening-readiness.json` containing
eligible candidate count, supported ticker token count, and pre-open
subscription frames sent (not broker acknowledgment). The completed report
provides observed seeded instrument count. Capture writes recheck card mount
and minimum reserve, and incomplete attempts remain intact.

### Runtime acceptance review — 14 December 2026

Authenticated Unified and Sectoral navigation, single-date/range history,
account universe display and passive Runtime verification were inspected on
release `116b85449a939ebc57db03845d7f316fb834b727`. The universe displayed
451 selected listings and 228 option-eligible listings at inspection; these
are observations, not configured fixed scanner counts. The live view reported
missing opening evidence and no actionable watches. At the closed-session
check the worker was unenrolled, with no completed evaluation in that worker.
This does not verify populated cards, market cadence or option protection.

The configured daily research preflight passed locally without broker calls.
The inspected 14 December attempt contained an isolated database but no
capture frames; its adopted observer reported FAILED with zero frames.
The snapshot file's last-write time was 10:14 IST. This alone does not identify
why preparation took that long. No completed original-source frames were
found in the inspected active research root or StepUp runtime attempts.
There is no current Unified CE/PE net-expectancy result from this inspection.

Daily snapshot preparation now checks its opening deadline before allocating
a destination, during SQLite backup progress (including busy retries), and
around integrity validation. The daily launcher passes the existing 09:15 IST
cutoff. Interrupted attempts remain preserved and cannot become a late full
session. Checks occur at progress boundaries; blocked filesystem I/O is not
promised to terminate at an exact wall-clock instant. Source prices, risk
settings and signal logic are unchanged. This change does not recover today's
missing opening or activate capture. The pinned research runtime must adopt
the change before it takes effect there.

### P0/P1 capture operations follow-up

The daily source database is now read within a pinned SQLite read transaction.
This prevents concurrent WAL writes from repeatedly restarting incremental
backup. The original opening cutoff still applies. The capture timer starts at
09:00 IST to allow preparation before 09:15. Broker login and the correct account
must be available before the scheduled start; the job never bypasses login.

Explicit research synchronization updates both the private source pin and the
systemd launcher override, checks for duplicate daily-capture timer commands,
and retires inactive duplicates without touching running capture processes.
The adopted observer identity includes a digest of its settings as well as source
revision, so a source-identical settings change no longer reuses an old plan.
Use `--adopted-day YYYY-MM-DD` before that session to freeze and arm the plan.

When PHP reference access is authorized and a session day is supplied, sync arms
an independent 08:59 IST source-only reference service. It has no broker DB,
quote requests or orders, and survives failure of Unified database preparation.
The daily pipeline joins the independently captured reference only after its
summary is available. Reference observations remain separate from original
strategy input. Completed original captures still drive exact replay,
account-scoped reconstruction/publication, all-ranks versus top-five comparison,
and common-instrument PHP paper comparison under the existing shared assumptions.
Missing evidence, quotes, marks or unresolved positions cannot become a complete
profitability result. Those numerical acceptance results need genuine sessions.

The storage-pressure unit records root/card free bytes and reserve status every
five minutes on the verified card. It never deletes backups or observations.
This is operational status, not an order control or a guarantee of future disk
space. Retired encrypted recovery images may be relocated only with verified
copies and retained source links; the independent canonical backup repository
must remain physically separate and is not a cache to purge.

Operational verification on 14 December: release 298b0d9 was observed healthy
in both local backend and web identities. Tomorrow's original capture,
independent reference and adopted observer timers were active; the frozen plan's
source, baseline and timer hash matched. One broker-capture timer was identified;
the reference and adopted observer have separate non-order roles. The source-only
reference access check parsed all 42 rows in its frozen reference set.

Root pressure was reduced by relocating two unused encrypted recovery containers
with full source/copy hash verification and retained source links. Existing
canonical recovery repositories were preserved. Retired scratch database copies
can be compressed inside the encrypted card with byte comparison before removing
only their expanded duplicates; market captures and ledgers are retained.
The initial full-database probe during heavy SD contention timed out and must not
be treated as normal capture-throughput evidence. Recheck actual preparation
without bulk maintenance and observe the genuine session. No profitability
acceptance is inferred from these operational checks.

Routine publication now preserves the candidate's author-written release fields
in the first-parent merge body, which is the history consumed by the release UI.
This does not change merge protection or trading authorization.
