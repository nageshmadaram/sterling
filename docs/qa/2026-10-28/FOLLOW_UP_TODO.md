# Sterling follow-up TODO — 28 October 2026

## Deferred by the operator

- [ ] Phone push re-registration, delivery and exact signal navigation. The operator
  explicitly deferred this check on 28 October. Do not send another test until
  they resume it. First verify the currently served public origin; temporary
  tunnel addresses can expire. Open that exact origin, sign in to the member
  account owning AA0595, and enable notifications on that device. Then send one
  clearly labeled test with real signal metadata and verify that tapping it opens
  that exact signal detail with Setup chart and Option chain. Record browser,
  phone, origin, title, delivery time and destination. Test background/lock-screen
  behavior separately. Provider acceptance alone is not proof of phone delivery.

## Awaiting device evidence

- [x] Reviewed the supplied screenshots and corrected player spacing, clipping,
  themes, header identity and controls. Automated visual/interaction evidence is
  retained for seven widths. Physical-phone acceptance of the latest rendering
  remains pending below. The requested desktop layout rollback is retained.
- [ ] Record channel/station, browser, network and separate initial/switch timings
  for both players. Latest operator report: "takes almost 2/3 seconds," without
  naming a player, stream or switch. Earlier report: BBC Earth US 1080 took about
  two seconds once. Neither observation is a formal multi-sample latency result.
- [ ] Confirm photo persistence after reloading on the phone. The operator already
  confirmed that cropping/saving works; repeat that flow only if a new defect
  appears.
- [ ] Recheck native mobile video edges, portrait/landscape, sheet dragging,
  play/pause centering, artwork/title spacing and both themes after screenshot
  corrections. Browser emulation cannot certify the physical video compositor.

## Automated verification completed — 29 October

- [x] Full backend rerun: 12,662 passed, 30 skipped. The earlier sampler timing
  failure is resolved. Current HLS/publisher refinements have 170 focused passes.
- [x] Full frontend rerun: 2,536 passed. Seven-width visual audit: 743 captures
  without horizontal overflow or uncaught browser errors. User creation and
  automatic browser refresh have separate actual API/browser receipts.
- [ ] Complete the deferred physical-phone media and push checks above. These
  remain distinct from automated evidence and are not marked certified.

Automated browser/API evidence is recorded separately in the acceptance register.
These TODOs are not a scheduled reminder or an assertion of complete certification.
