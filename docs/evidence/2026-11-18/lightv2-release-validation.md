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

The full frontend suite is still running. So far two DeliveryFlowView failures
and one Administration failure have been reproduced by running their unchanged
suites on main a2a13cdb7d700ea11e7744e75eed008ca97e9824 with the same dependencies.
The full run is not claimed as passing. Final counts belong in the PR and task
record after completion.

WebKit downloaded but required host libraries (libicu74, libxml2 and libmanette)
are unavailable. Safari, physical Android/iOS, and real-device safe-area behavior
were not tested. Chromium checks use synthetic intercepted API/WebSocket data;
they do not connect to production accounts, place orders, or exercise live trading.

Remote GitHub Actions previously could not start due account payment/spending
limits. Travis failed preflight and canceled all three test jobs. These are not
passing CI evidence. Updated head checks must be inspected after publication.

Delivery status: candidate only; not merged or deployed at this record's creation.

## User verification after a successful release

1. Open Appearance and choose LightV2. Other saved theme choices remain intact.
2. Click the black terminal button on phone or desktop. Expect a dismissible
   navigation drawer showing only authorized workspaces and modules.
3. Choose Positions. Expect its content pane and a closed drawer.
4. Open Profile, edit the display name, then close without saving. Expect an
   unsaved-changes prompt; Keep editing preserves the draft.
5. Compare both health/build identity endpoints locally and publicly with the
   actual merge SHA before reporting deployment.
