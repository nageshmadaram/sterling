# Autonomous InstaBox execution bridge

The existing Ubuntu routine deployment timer submits a separate, bounded
systemd user job after publishing main. No new SSH credential, runner token,
research-specific production restart, or direct chat SSH access is required.
The first request is `requests/current.json` with action `sync_qa`. To request
a fresh sync/QA, commit a new unique request ID to canonical main. The first
attempt binds the source SHA before remote execution; retries never silently switch source.
Eight attempts maximum, at least five minutes apart. No arbitrary shell job,
dataset export, live operation or broker credentials are supported.

The bridge uses the existing strict-host-key SSH alias, transfers exact committed
Git objects (no history or untracked files), validates dedicated remote checkout,
shares the research lock, runs pinned provisioning and remote QA. Dirty source,
changed dependency lock, unavailable SSH and compute contention fail closed.
The existing managed Python 3.12 and dependency environment are prerequisites.

Local receipts and logs: `~/.local/state/sterling/instabox/bridge/` (or XDG state).
A receipt-only commit is pushed to `preserve/instabox-evidence` using existing
Ubuntu Git write authentication. Never pushes main/dev; normal fast-forward only.
No raw logs, market data, secrets or full output published. If write auth fails
after success, next poll retries receipt publication without repeating QA.
The retained evidence branch is not an application branch.
To disable locally, create the file `DISABLED` in the bridge state directory.
The existing Ubuntu deployment timer must be online; provider sleep/resume and
network behavior are verified only when the first bridge receipt arrives.
A successful receipt certifies source sync, synthetic provision smoke and QA,
not real historical performance, exact public deployment or live authority.

## Replay jobs

New fixed actions: `snapback_synthetic` (six synthetic policy checkpoints, no market data) and `snapback_replay` (requires `dataset_sha256`). Inputs and durable checkpoint archives reside in the private sibling directory `Sterling-InstaBox-Research`, on the same storage volume as the canonical checkout. Historical dataset must be a previously exported, schema-validated `KITE_OBSERVED` file at `inputs/<sha256>.json`, with a separate operator-owned mode-0600 `inputs/<sha256>.approval.json` containing exactly `{"dataset_sha256":"<sha256>","allow_remote_replay":true,"allow_aggregate_publication":true}`. These approvals must reflect actual data rights; the bridge cannot establish licensing. No automated broker access or data export is added. A fresh request ID is required for a different job. Each replay invocation has a 45-minute budget and resumes from local validated checkpoint archives. A GitHub receipt publishes only validated counts, closed-contract aggregate net results, dataset and archive hashes and research-only flags; raw data, symbols and per-contract results remain local. Independent contract sums are not portfolio P&L. Synthetic results never establish profitability. The systemd unit budget is 115 minutes; interruptions can still occur and are bounded by existing retry policy.

Parallel replay uses a maximum of four processes per bounded checkpoint batch, with a single writer and resource-aware admission. Synthetic acceptance compares every checkpoint and summary against sequential computation and verifies interruption recovery. Actual worker count is recorded in private execution logs; no speedup or trading edge is assumed.
