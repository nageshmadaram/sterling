# Status, GitHub setup and interface audit follow-up

Tracking: `201913831feb`. Baseline: deployed PR584, `2c1cf2ee`.
Candidate branch: `fix/audit-status-setup-20261108`.

The user will supply GitHub App credentials later. This change prepares the
existing administrator setup; it does not configure or claim a working connection.
Readers use Sterling's GitHub viewing permission without Kite or a GitHub login.
A fixed Cloudflare URL is unnecessary for the shared App connection.

## Concrete corrections

- File selection accepts only the latest asynchronous read. Replacing a file,
  losing setup permission, disconnecting or leaving the component invalidates a
  pending read. Save attempts discard the key; empty files cannot be submitted.
  The administrator's inputs stay fixed while the server tests the connection.
- Backend observations require one listener, the same operating-system user,
  the same checkout's backend directory, a recognized uvicorn command and fresh
  health. An authorized external restart refreshes observed PIDs and clears only
  known transient warnings. Unknown processes and unrelated warnings remain
  unverified. Observation never grants control of the external supervisor.
- Status and Replay are actions outside the phone pane tab group. CSS ordering
  preserves the configured bar positions. Terminal filters expose options only
  while open, support keyboard navigation/dismissal, use 44px menu choices and
  stay within the viewport. The old synthetic change-event tests now use the
  actual controls.
- Stellar's browser-bar colour uses its actual app surface. The horizontally
  scrollable system-status strip is keyboard reachable.
- Pane freshness text retains full contrast while fetching and returning to an
  error state. Colour changes apply immediately, including calm-motion themes;
  the loading control remains disabled while its status stays readable.
- The regression catalogue grows from 26 to 28 families. Native release/process
  checks and seven-theme phone/desktop accessibility checks join the report.
  Mixed backend/scripts JUnit cases retain their actual source paths. Legacy
  browser cases recognize the current app shell and wait for startup readiness.

## Verification and delivery boundary

1. Open GitHub setup as the administrator. Expand the registration checklist;
   it must describe the shared reader model and require no fixed Cloudflare URL.
2. In synthetic fixtures, replace files rapidly, fail a save and revoke setup
   permission during a read. Only the latest file may be submitted; discarded
   keys cannot reappear. No real key is part of automated verification.
3. At 390px and 1440px, check all seven themes across the chooser, Kite,
   Administration, sign-in, TV and Radio. Use skip links, pane arrows and
   terminal filter keys. Check menus and status-strip scrolling.
4. Run the combined catalogue and inspect actual case failures, missing scopes
   and source freshness. Test success is synthetic regression evidence.
5. For publication, preserve the backend's actual loaded revision, existing
   frozen release, SAFE_MODE/HALT, credentials and branch protection. Use the
   native independent UI compatibility gate. Reloading the presentation manager
   must stop only its web/dev/tunnel children; no backend restart is required.
   A Quick Tunnel may receive a new URL after that presentation reload.

The user subsequently selected full activation with a replacement Cloudflare
address. Keep the canonical backend checkout pinned and deploy the reviewed
manager Git blob as a versioned presentation artifact under `scripts/`, with an
exact local Git exclusion for that artifact. The existing `sterling-web.service`
override selects the artifact by its verified commit and checksum. Restart only
that web unit after checking its process group is separate from
`sterling-backend.service`; preserve all other unit settings and backend files.
Verify the new manager's source, backend PID/health, observed listener ownership,
native UI compatibility proof and new public URL before claiming activation.
For this operator-driven update, set `STERLING_DEPLOY_NOTIFY=0` and
`STERLING_ACCESS_NOTIFY=0` in the web-unit override so publishing does not send
outbound deployment or address notices. Existing broker alert settings remain
unchanged. Use the web service for subsequent presentation-manager restarts;
keep the backend checkout pinned until separately authorized maintenance.

The initial exploratory failures are retained as historical evidence. Exact
candidate results, merge identity and live publication proof belong in the PR
and live To-do as those stages complete. This document does not claim deployment.
Real GitHub access, physical handset, media-provider and notification acceptance
remain separate. CI billing repair is deferred; unavailable CI is not a pass.
Live trading remains NO-GO.
