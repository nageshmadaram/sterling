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
