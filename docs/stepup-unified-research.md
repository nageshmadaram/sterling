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
`~/Sterling/.runtime/stepup-unified-config/unified-research.json` (private permissions) with these fields:

- `authorized`: explicit true to authorize broker market-data access;
- `source_commit`: exact pinned checkout commit;
- `source_db`: absolute source SQLite path (read-only backup; outside research_root);
- `research_root`: dedicated owner-only directory with adequate storage;
- `account_scope`: exact 24-hex account scope; no ambiguous account selection;
- `settings`: absolute path to explicit research settings JSON;
- `minimum_free_bytes`: explicit positive storage reserve;
- `interval`: 15–25 seconds (15 recommended for this experimental rolling-window implementation);
- optional `classification`, `universe_config`, `publish_state_root` absolute paths.

Use a private systemd environment file `~/Sterling/.runtime/stepup-unified-config/unified-research.env`
with `STERLING_UNIFIED_PYTHON` pointing to the installed backend interpreter and
`PYTHONPATH` containing the pinned worktree backend and root. Supply the existing
authorized credential-decryption environment securely; do not copy credentials
into repository files or reports. The broker must already be logged in at capture
start; the scheduler never performs login or bypasses broker authorization.

Use `python -m scripts.run_stepup_unified_daily --config /absolute/config.json --check` with the pinned research environment and `STERLING_LIVE_EXECUTION=0` to validate setup without broker requests or DB writes. `bash scripts/install-stepup-unified-timer.sh --install-disabled` installs disabled user units after local permission and systemd syntax checks. It never enables the timer or starts capture. Configuration and authorized credential access must be supplied locally. All research input/output paths must resolve onto the mounted Sterling card, including the source database, settings, optional classification and universe files, and publication root. The installer intentionally refuses to replace active, enabled, or differing existing units; migrate older units explicitly without enabling capture. The storage-card marker and systemd unit registrations remain OS control metadata.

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


### Candidate offline acceptance on the installed card

For the current Unified candidate, use the card-only offline gate rather than
the older CI-oriented shell verifier (which uses a system temporary directory).
From the dedicated clean pinned checkout, using its already installed Python
and frontend dependencies, run:

```bash
cd /absolute/card/path/to/pinned-checkout
export STERLING_LIVE_EXECUTION=0
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/backend:$PWD"
"$PWD/backend/.venv/bin/python" -m scripts.verify_stepup_unified_candidate \
  --commit "$(git rev-parse HEAD)" \
  --output /absolute/card/path/to/unused-validation-directory
```

The output parent must already exist on the installed Sterling card and the
output directory must not exist. Use the actual installed interpreter path if
different. The checkout and frontend dependencies must resolve onto the card.
No dependencies are installed by the gate. It checks backend imports and
read-only API route contracts, focused StepUp backend and frontend tests,
TypeScript, and the frontend build. Child environments are isolated before
application imports, and validation logs and build output are on the card.
A source PASS is not authenticated runtime acceptance or evidence of returns.
The scheduled capture also verifies its pinned checkout is on the card and
uses private card-backed temporary and cache paths. No automatic CI changes,
timer activation, deployment or order execution are part of this gate.


### Original signal age challenger

The optional `friction.entry_controls.max_signal_age_ms` is a positive integer
limit measured from the immutable first recorded original ticker qualification
for the listing and ladder transition. New ticker observations and entry-depth
retries do not restart that clock. It is checked before intent creation, retry
admission and paper fill; missing, future, timezone-free or other-session
qualification timestamps cannot admit an entry when this control is enabled.
It is only supported with the original ticker source.

This differs from `max_intent_age_ms`, which measures elapsed time since the
first option entry intent. Both limits are inclusive at their configured
boundaries. No default signal-age limit is imposed, and the existing baseline
settings remain unchanged. Choose and freeze any challenger limits before the
capture. The capture interval is 15–25 seconds plus variable request latency
when requests exceed the interval; an intent-age limit shorter than the
actual time between frames may reject every otherwise eligible later fill.
Do not infer strategy quality from such a configuration or select thresholds
from an evaluation session's outcomes. Compare on identical recorded evidence,
including unavailable contracts, execution costs and unresolved positions.


### Matched multi-session entry and trailing comparison

The existing multi-session comparator accepts an optional
`--challenger-settings /absolute/card/path/challenger.json`. Supply two or more
completed capture directories with repeated `--capture` arguments, all from
the same clean pinned source revision, original account scope, baseline
settings, universe policy and capture interval. The settings file contains the
full original settings object, changing only `friction.entry_controls` and/or
`friction.trailing_controls`. Capital, session loss limit, premium risk,
spread limits, slippage scenarios and other fixed settings must match.
Each original capture must reproduce exactly before its challenger replay.
Results include the matched Unified lane for each slippage scenario, daily
net closed P&L, modeled charges, observed net expectancy and drawdown.
If either replay has incomplete evidence, unresolved positions or missing
liquidation marks, or if the challenger requires an unrecorded contract,
the complete matched delta is null. The observed closed-trade delta remains
explicitly partial. These are retrospective paper comparisons on captured
quotes, never a promotion or live execution authorization. Freeze prospective
challenger settings before collecting independent evaluation sessions; do
not tune them using the evaluation results.


### Predeclared concurrent Unified challenger

Retrospective sensitivity cannot recover option depth for contracts that the
baseline stopped holding. To capture both paths prospectively, freeze an
optional `friction.prospective_challenger` object inside the existing research
settings before starting an original-ticker capture. It contains only
`entry_controls`, `trailing_controls` and/or `target_extension_controls`
overrides, using the validated control schemas. At least one effective control must differ from
the baseline. There is no default challenger and no recommended threshold.

Each Unified slippage scenario gets a separate paper lane with identical
capital, portfolio limits, premium risk and friction assumptions. Both
baseline and challenger consume the same observation frames; the collector
requests the union of required held and pending option contracts before
each option response. The full report records the challenger separately
under `prospective_challenger`; the existing published history remains the
baseline policy view. The multi-session comparator automatically includes
`matched_prospective_challenger` for these captures. Do not combine these
captures with retrospective sensitivity. All original manifests and reports
must reproduce exactly; missing quotes or unresolved liquidation prevent a
complete matched performance delta. Shared extra requests can affect
capture latency, so do not treat concurrent results as a claim about the
latency of a baseline-only collector. Predeclaration is not by itself
independent holdout validation; no profitability or live eligibility
is established.


### Conditional target extension (prospective challenger only)

The optional `friction.prospective_challenger.target_extension_controls`
object has exactly two fields:

- `min_locked_r`: positive multiple of the initial premium-risk budget that
  must already be protected by the modeled premium trailing stop.
- `max_extension_ms`: positive integer maximum extension duration, measured
  from the original target observation receipt, not the next poll.

No default values are selected. At the original target observation boundary,
extension requires already-active premium trailing protection, a sufficiently
recent previous option quote, a current eligible original ticker row in the
same direction, and a price still on the favorable side of the position's
original target. The target observation must follow the paper entry and have
a valid same-session receipt clock. The deadline never resets. A later quote
cannot retroactively authorize extension. After activation, fresh executable
bid depth is required at each option observation boundary. Lost underlying
eligibility, a directional reversal, a retracement through the original
target, missing depth, loss of the recorded target outcome, the premium stop,
the session loss limit or the extension/session deadline can trigger an
exit intent. Liquidation still requires later observed executable depth.

The original underlying target ledger and baseline exit remain unchanged;
the separate paper challenger records a TARGET_EXTENSION_STARTED event.
The prospective comparison measures its subsequent liquidation and costs
using shared capture evidence. A modeled protected profit is not a guaranteed
fill or guaranteed return. Retrospective settings cannot enable this
extension because the additional held-contract evidence may not exist.
