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
