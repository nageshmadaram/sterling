# LightV2 release candidate verification

PR: https://github.com/nageshmadaram/sterling/pull/721
Todo ID: 404b1dccb112
Base: a2a13cdb7d700ea11e7744e75eed008ca97e9824
Original candidate: 94331df281894695060a52c273812e3bded95b36

The user waived only optional independent PR review. Branch protections and the
presentation-only compatibility gate remain active. No backend, broker session,
trading setting, SHADOW or SAFE_MODE changes are part of this release.

## Corrected blocker

The original Light terminal used fixed viewport positioning. In the LightV2
shell it covered the black navigation trigger. Browser click acceptance exposed
this failure; scoped relative positioning contains the terminal in the content
area. The same production-build acceptance passed after that correction.

## Executed validation

- Fresh npm ci from unchanged lockfile completed in the isolated checkout.
- npm run build passed, including TypeScript, Tailwind and Vite.
- 57 tests across the four changed regression suites passed.
- Seven UI-guideline rule tests passed.
- Five production-build Chromium acceptance tests passed: 320px, 390px,
  844px landscape, 1440px desktop, and a user without Kite access.
- Browser tests exercise real pointer clicks, drawer focus trap and return,
  module navigation, profile draft guard, mobile input size, long profile name,
  viewport bounds and absence of broker requests without a Kite grant.
- Narrow-screen account screenshot visually inspected.
- Original-candidate frontend-only compatibility check passed against running
  backend a2a13cdb7d700ea11e7744e75eed008ca97e9824. The publisher must recheck
  the final merged commit before promotion.

## Known limits and comparison

The full frontend suite was stopped to reduce resource pressure on the live
host and did not produce a final pass count. It reported two DeliveryFlowView
failures and one Administration failure, all reproduced on unchanged main.
Those tests referenced old accessible names and the old default Telegram tab.
The assertions now target the actual labeled selector, Telegram workspace title,
and Bot connections tab. No behavior assertions were removed. The delivery
suite subsequently passed all 21 tests, and the administration suite passed
all 17 tests; the combined final changed-area run is recorded in the PR.

While checks were running, backend readiness became unavailable: local backend
/health and /api/v1/health/live timed out, and the publisher reported an unknown
backend revision, backend_process_verified=false and public HEALTH_HTTP_503.
The supervisor retained its original PID. No service was restarted and no
broker, SHADOW, SAFE_MODE or trading controls were changed. The compatibility
gate must recover before a presentation promotion; a previous passing proof is
not a current authorization to publish.

WebKit downloaded but required host libraries (libicu74, libxml2 and libmanette)
are unavailable. Safari, physical Android/iOS, and real-device safe-area behavior
were not tested. Chromium checks use synthetic intercepted API/WebSocket data;
they do not connect to production accounts, place orders, or exercise live trading.

Remote GitHub Actions previously could not start due account payment/spending
limits. Travis failed preflight and canceled all three test jobs. These are not
passing CI evidence. Updated head checks must be inspected after publication.

Delivery status: candidate only; merge and deployment held while current backend readiness and immutable compatibility proof are unavailable.

## User verification after a successful release

1. Open Appearance and choose LightV2. Other saved theme choices remain intact.
2. Click the black terminal button on phone or desktop. Expect a dismissible
   navigation drawer showing only authorized workspaces and modules.
3. Choose Positions. Expect its content pane and a closed drawer.
4. Open Profile, edit the display name, then close without saving. Expect an
   unsaved-changes prompt; Keep editing preserves the draft.
5. Compare both health/build identity endpoints locally and publicly with the
   actual merge SHA before reporting deployment.

## Resumed verification — 18 November 2026, 10:45 IST

Host readiness recovered without a restart. The backend again reports immutable
revision a2a13cdb7d700ea11e7744e75eed008ca97e9824; listener 2476918 and supervisor
2476895 retain their captured process start identities.

The later ProfileMenu failure waited for a lazily imported AppearanceSettings
module using Testing Library's default DOM polling deadline. The test now awaits
Vitest's dynamic-import completion inside React act before checking the rendered
region. Content, keyboard navigation and URL assertions are retained.

All 95 tests across the six relevant suites passed in a single bounded-worker
run after this change. No full-suite passing result is claimed. Production code
is unchanged since the successful five-case browser acceptance run and the
navigation containment fix. Previous Safari and physical-device limitations
still apply.

Optional independent review remains waived. No required branch protections or
presentation/backend compatibility checks are waived. Current-head build,
protection, CI and compatibility evidence must be inspected before merge; exact
local/public identities and backend process continuity must be verified after
publication. Delivery is still candidate-only at this record's creation.
