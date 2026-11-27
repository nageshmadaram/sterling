# Apex consolidated validation workflow

This local offline workflow compares one immediate-target baseline, one
candidate policy with the training-only option-side probability gate, and
the same candidate under increased execution cost/slippage and latency.
The holdout cutoff, support requirements, budget and all scenarios are
included in the plan digest. No scenario is selected from holdout results.

From the backend directory, using the backend Python environment:
`python -m app.engines.apex.validate_cli --plan /private/plan.json --digest-only`.
Before collecting the intended experiment, put the returned digest into
the top-level server configuration key `research_validation_digest`.
Use a new experiment ID for changed plans; the existing configuration
fingerprint also binds this key. The plan JSON has specification, budget,
baseline, candidate and stress objects, plus a sessions array of distinct,
sorted ISO session dates, matching the dataclass fields in
validation_workflow.py and the corresponding policy modules.

After collecting normally closed runs, invoke:
`python -m app.engines.apex.validate_cli --plan /private/plan.json --db /private/apex.db --owner OWNER --account ACCOUNT --runs RUN1 RUN2 ...`.
Supply the exact account and every frozen planned session, including
zero-opportunity days. Missing or extra sessions block evaluation. The CLI opens an existing SQLite journal read-only.
Keep output private because it includes research trade identities.

EVIDENCE_BLOCKED means invalid or insufficient scoped evidence; CRITERIA_NOT_MET
means the descriptive comparison did not satisfy the fixed requirements;
DESCRIPTIVE_PASS means those requirements were met on that observed cohort.
Exit 2 means blocked or not met. None establishes profitability in future
markets, calibration, or live eligibility. Run configuration binding is
not independent timestamp attestation. Calendar matching proves the declared
dates are represented, not uninterrupted capture or full exchange coverage. No broker calls.


## Capture continuity protocol

New paper workers record observed disconnect boundaries at the last durable
consumed frame sequence, and require a final worker-stop boundary before
normal journal closure. Replay resets active paths and feature/ranking
history before processing the next frame, even when its epoch and sequence
appear contiguous. Frozen validation rejects legacy captures without this
protocol. Use a new experiment ID for new protocol captures; configuration
fingerprints intentionally distinguish old and new runs. Old runs remain
available for explicitly limited exploratory replay. A marker is evidence
of an observed interruption, not proof that all disconnects were observed
or that exchange capture was complete.


## Missing continuation evidence

New worker configurations record continuation_evidence_protocol=1. The
execution machine and replay distinguish observed continuation failure
(False) from unavailable momentum (None). Unknown momentum is unresolved
when a decision depends on it; it is not a confirmed nonfill or a simulated
reversal exit. Directly observed stop, time and immediate-target exits and
already-pending exits may still resolve using valid depth. Unresolved
exposure retains capital and halts paper admission. Raw historical frames
can be re-evaluated under the new semantics, but old runtime outcomes are
not silently rewritten. Use a new experiment ID for new worker captures.


## Restart safety

Run creation now checks all earlier account-scoped runs inside the same
SQLite write transaction. A failed, interrupted, still-open or unresolved
run blocks new paper admission; a normal close is not itself proof of
resolved exposure. Explicitly confirmed nonfills and closed outcomes may
permit a later session. Report metrics and recent events are read from
one database snapshot. Capture cleanup failure is recorded as a failed run
rather than closing the journal successfully first. There is no automatic
reconciliation override: operator reconciliation remains a separate missing
workflow. Never delete evidence to bypass this gate.


## Simultaneous observations

Journal-derived paths carry the original capture signal sequence.
Simultaneous signals can be ordered deterministically within one session
without relying on input order or token sorting. Missing or conflicting
sequence evidence still blocks ambiguous cohorts. Settlement at the same
millisecond remains conservatively deferred until all admissions at that
clock; this is not exact exchange execution ordering.


Ranking diagnostics use a read-only snapshot; only strategy processing
can expire candidates. Consolidated reconstruction now shares a single
one-million-quote budget across all training and holdout runs, enforced
during reconstruction before additional quote allocation. Exceeding the
budget blocks the comparison rather than selectively dropping paths.
The standalone model fitting entry point enforces the same quote cap.
These limits are engineering resource bounds, not statistical guarantees.


## Frozen observation windows

For journal-backed validation a full plan is now required in the worker
configuration as research_validation_plan, including capture_window
{start:"09:20",entry_end:"09:29",end:"09:30",max_gap_ms:10000} (illustrative, not optimized).
Start/end are IST HH:MM inside 09:20–15:15; the maximum admitted receipt
gap is 1–30 seconds. The plan digest is derived before capture, and a
supplied digest must match. The session must belong to the declared
calendar. The worker admits only within the declared window and stops at
its end; outstanding paths remain unresolved, not forced fills.
Consolidated validation checks the recorded admitted receipt sequence,
including both edges and interior gaps. A manually shortened session
cannot pass this check. This is aggregate receipt coverage, not proof
of per-contract coverage, absence of brief disconnects, or all exchange
ticks. The existing 200,000-frame and quote limits still apply; choose
bounded windows and universe before capture, not after outcomes.
Legacy plans without windows can still be parsed for exploratory
in-memory comparison but cannot pass journal-backed frozen validation.
New plan digests and experiment IDs are necessary. Forward paper runs
reuse the source plan window. No real market validation is claimed.


The required entry_end clock precedes end; the intervening interval is
reserved for observing existing entry/exit paths, not generating new
signals. Both runtime and independent replay apply that cutoff using
recorded Unix receipt time. Worker startup checks the tail against two
execution horizons, the worst planned exit delay and two quote-gap
allowances. It refuses a start after the permitted initial coverage
tolerance before creating a journal run. Neither the tail nor a timely
start guarantees resolution; missing executable quotes remain unresolved.
The full plan, including entry_end, changes the experiment digest.
