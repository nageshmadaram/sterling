# Sterling Release Control — read, request and reconcile

Status: source implementation awaiting coordinated host rollout. **No source PR merge, UI button or GitHub notification alone installs backend code on the trading host.**

## Navigation and access model

- **Administration → Release Control**: operator dashboard. The designated administrator is the only user permitted to manage grants.
- **Administration → Users → Access → Release Control**: give each account independent **View** and **Request safe fetch** permissions, or revoke them. Fetch permission may have an explicit expiration timestamp. New accounts start with neither permission; disabled users have neither.
- **Release notes → Release Control**: users with View permission can see read-only diagnostics without a Kite feature grant. Users without permission cannot request status or fetch; the section is hidden for confirmed 403 denials.
- All privileges are persisted in the existing SQLite configuration policies; authorization is checked on every HTTP request, including from simulation views, and uses the authenticated MFA-bound user identity. Client-side hiding is not authorization.

| Account | Inspect release | Signal safe refresh | Change policy | Backend/restart/broker |
|---|---|---|---|---|
| Designated active admin | Yes | Yes, only when manager verified | Yes | No browser authority |
| Granted viewer | Yes | No | No | No |
| Granted viewer + refresh | Yes | Yes, when grant unexpired and manager verified | No | No |
| Revoked, expired, suspended or Simulation | No / fail closed | No | No | No |

## State and provenance

The page deliberately shows *five separate* commit identities and never conflates them:

1. Latest GitHub `main` (fixed-origin GitHub API, 60-second successful cache, read-only GitHub App when configured; otherwise public API; UNKNOWN when inaccessible).
2. `origin/main` last fetched by this presentation manager (manager status snapshot, not automatically latest GitHub).
3. Immutable frontend SHA in the manager's published manifest.
4. Frontend SHA actually answered by Cloudflare's anonymous `__sterling_web_health` route (observed every ~15 seconds and rejected if older than 30 seconds).
5. Running backend SHA as observed by the manager; may legitimately differ from a frontend-only compatible release.

Manager state must be no older than 15 seconds and its `/proc` command, UID and instance path must match a verified canonical `scripts/sterling_stack.py` or an immutable `scripts/.sterling-web-<SHA>.py` supervisor. This mirrors the CLI's pinned-process contract; arbitrary scripts, symlinks, stale PIDs and wrong checkout directories are rejected. Stale, absent or malformed evidence is shown as **unverified**. A matching public frontend SHA does **not** prove the running backend was upgraded. Build-success and a real public probe are separate evidence. A GitHub PR being merged does **not** prove any host deployed it.

## Safe button actions

`Check status` is read-only and never runs Git or touches the broker.

`Fetch latest safely` is an authenticated, scoped, throttled POST (`/api/v1/deployment/control/refresh`) that wakes the **existing** supervisor via its `trigger-fetch` file. The supervisor is the **only** process allowed to fetch `origin/main`, compile, validate frontend/backend source compatibility and atomically publish an eligible frontend. The button immediately returns `queued_not_deployed`, *not* `deployed`. A written timestamp plus supervisor's subsequent `trigger_consumed` and `release_check_completed` timestamps distinguish `queued`, `processing`, `checked`, and `blocked`; none of these alone means backend upgrade.

- The request refuses when the manager identity/freshness is unverified, the publisher is not pinned to `origin/main`, or the user lacks a current grant. Requests share a global cooldown and must not invoke process execution in the API.
- The existing `/api/v1/deployment/trigger` compatibility alias now checks the same grant and manager instead of permitting any signed-in user.
- GitHub webhook wake-up requires a configured SHA-256 signing secret; unsigned events fail closed, and only a signed `push` for `refs/heads/main` triggers the manager.
- No web endpoint may restart an adopted backend, reinitialize Kite sessions, change execution switches, bypass release certification, tamper with CI, or rotate a broker service. Backend restart is deliberately **not** a granted action.

## Recovery steps for merged-but-unpublished code

1. Use Release Control to compare GitHub main, manager-fetched main, immutable published frontend, public Cloudflare revision and running backend. Click **Check status** to refresh observations.
2. If only fetching is behind and the user is authorized, request a safe fetch and observe the queued/consumed/checked state. Inspect the manager's sanitized failure code if the fetch or build is blocked.
3. If frontend and backend compatibility fails, the source merge has introduced backend/API changes. **Do not force-promote the UI.** A host operator must perform the independently reviewed, coordinated backend/client rollout after database backup, tested restore, production key provisioning and authorization review.
4. If public Cloudflare differs from the local published SHA, investigate tunnel/gateway identity and cached content separately. An old browser tab can reload **only after** the public web-health endpoint confirms the new immutable SHA.
5. If GitHub CI fails with no runner and zero job steps, fix the verified account/runner problem separately; a fresh fetch is not a CI substitute.

The first installation of Release Control itself requires a coordinated host/backend/frontend deployment; an old backend cannot serve new Release Control routes. Trading stays OFF/NO-GO unless independently approved. Never claim success without exact post-deployment SHA and authentication evidence.
