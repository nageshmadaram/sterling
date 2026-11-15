# Login-only public delivery: backend-compatible release candidate

Status: **review candidate; NOT production-certified or deployed**.

## Proven immutable baseline and scope

- Running backend **must** report SHA `5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4` and the active immutable frontend must be at that same SHA. A public frontend SHA does **not** prove the backend SHA.
- This branch forks the exact baseline commit and backports the already-merged login-only frontend/gateway security patch from main PR #671. Its `backend/app/` and all other backend runtime files are identical to that baseline, as are four critical frontend API and build contracts. New backend/test files are offline only.
- Only a reviewed web supervisor and Node gateway may restart. The script must fail closed if the running backend revision, tracked backend files, active frontend, gateway module hashes, service ownership, disk reserve, public TLS, or local/public HTTP release proof is different.
- The isolated staged frontend is built from a pinned remote release ref; it cannot be assembled from an uncommitted working tree. A 0600 short-lived HMAC operator probe authenticates release identity, not application data.
- The installer changes four gateway helper files and two publisher enrollment variables, and activates a reviewed pinned web-only supervisor. It deliberately does **not** modify the backend application, execute a broker command, or authorize live trading.

## Acceptance evidence required

1. Offline: TypeScript check, immutable frontend build, Chromium login/deep-link/MFA, HTTP/WS gateway negatives, release-probe validation, frontend login/recovery/Telegram tests, backend auth and authorization tests.
2. Host: exact running backend PID/SHA unchanged; no local source delta under backend runtime; source ownership, immutable baseline, Cloudflare named hostname and free disk reserve established before any service change.
3. Local and public: `/login` standalone document **200**; unauthenticated `/administration` **302** to login; actual private JS **404**; `/sterling-build.json` **404** anonymous; `/__sterling_web_health` SHA visible only with exact signed proof; `/api/v1/auth/me` **401** anonymous; independent MFA/refresh/revocation journeys accepted.
4. Independently review rollback and tenant/authorization rules. Do not confuse source merged or a successful Git push with host deployment. Keep SHADOW/SAFE_MODE, execution limits and broker routing unauthorized.

## Non-goals and explicit limits

- This is not approval to merge or deploy newer runtime differences in `backend/app/api/v1/endpoints/kite.py` or other backend files from main. The mainline frontend-only script correctly blocked such a rollout.
- The public backend version remains as-is; browser clients can inspect any JS legitimately delivered *after* authentication. Server-side authorization, not JavaScript obfuscation, enforces user permissions.
- GitHub-hosted CI may not run because of account billing; local tests are evidence, not substitutes for required independent production review.
- Public tunnel connectivity and active broker exposure cannot be established from an isolated engineering workspace. Production verification must occur on the Sterling Ubuntu host.

## 15 November: strict systemd identity repair

The Ubuntu host reports a structured `ExecStart` record whose command is
`backend/.venv/bin/python scripts/.sterling-web-91dad760b7c22e70ea8bf7b15589b8df9ae6baad.py run --all --skip-build`
(with absolute checkout paths). The former substring required adjacent
`run --skip-build`, so it rejected the reviewed `--all` form. The file's Git
blob was independently checked as `63b2bac5d4ebbd1614574bda3cde49883744697e`.

The replacement validator accepts only the exact canonical baseline source or
that exact pinned manager source, the checkout's interpreter and working
directory, one structured systemd command and two exact argument sequences.
It also compares the running process command, executable and working directory.
Wrappers, additional arguments, unknown manager commits, changed blobs and
symlinked manager files are rejected. The target override and restarted process
must match the exact target commit blob and preserve the original arguments.
The named-tunnel status must belong to the same systemd manager PID.

During inspection, another release published workspace-settings commit
`c507af929cb5f1374a7264ab7232dc8ef82ac190`. This candidate merges that history
and retains its exact two changed frontend files. The installer recognizes
only that explicit published baseline or the original `5cdf0498` baseline;
it requires ancestry and exact retention of the workspace fix. The backend
baseline remains `5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4` in all cases.
No unknown newer UI is replaced. No backend source exemption was added.

The new release ref is
`release/security-login-only-service-identity-20261115`. Fetch it, compare the
full 40-character commit to the supplied pinned SHA, then execute the installer
from that same Git object with that SHA as its sole argument. Do not reset or
merge the live main checkout. The installer stages before activation, preserves
old publisher enrollment and gateway/drop-in files for rollback, and reconnects
only the web supervisor's existing named tunnel. Rollback reverts only its own
published pointer; once the local protected boundary is proven it remains active
if public-edge verification fails. Public success still requires signed exact
release proof. Backend supervisor PID and health SHA are checked again.

Operational verification (not a deployment claim):
1. Run the pinned command on the Ubuntu host; expect a refusal before activation
   for unknown service identities, backend SHAs, published releases or insufficient
   disk reserve. Never bypass a refusal.
2. On success expect the exact release SHA verified locally and publicly, login
   document 200, private document redirect and private assets/metadata denied.
3. Confirm backend SHA/PID unchanged and inspect the saved rollback evidence.
   Release-log UI verification remains pending until deployment.

Validation: 147 Python checks passed, including actual-format service fixtures,
Git blob/process identity negatives, exact current-release retention, publisher
compatibility/staging/probe coverage and executed rollback scenarios. The host
identity validator passed read-only. The full frontend build (including TypeScript),
7 Node gateway/login-boundary tests and 19 workspace-settings tests passed in
the isolated Box checkout of candidate 3df5701d8. The host dependency cache was
missing qrcode and Tailwind CLI; no host dependencies were installed or changed. Source publication is distinct from
production deployment; this repair has not restarted any live service.
