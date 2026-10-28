# Expanded player artwork refinement — 29 October 2026

The supplied portrait references guide the composition: radio uses a centered
square cover capped at 69% of viewport width and 38% of viewport height; TV
keeps a wide 16:9 native video centered above the first-screen control group.
Short portrait screens retain all controls. Existing landscape playback,
Surprise, queues, sheets, keyboard controls and workspace features remain.

Radio artwork captions retain the station name and supplied frequency/band,
including subtitle frequencies such as 101.9 FM. Internet-only stations say
Internet radio. Song metadata cannot replace this station identity. Broadcaster
logos use contain fitting; captions remain legible in both application themes.

## Execution evidence

- `browser.log`: all 41 media browser journeys passed.
- `final-focused.log`: four final-source portrait/landscape/corner checks passed
  after consolidating TV geometry rules and tightening frequency matching.
- `unit.log`: 30 runtime/export tests passed, including station switches,
  frequency captions and deterministic standalone regeneration.
- `build.log`: TypeScript/Vite production build passed.
- 12 reference captures: Light/Dark, radio/TV, 320×568, 393×844, 600×844.
- Four playing captures and `controlled-playback.json`: actual native audio and
  decoded HLS video under controlled loopback fixtures; 10 samples each.
  Radio median 58.3 ms/P95 131.8 ms; TV median 133.8 ms/P95 253.8 ms.
  These are browser-emulation decoding measurements, not physical-phone,
  broadcaster, mobile-network or speaker startup times.

The full preceding acceptance evidence remains in `../stream-health-release/`.
This refinement does not repeat the full backend suite or claim final physical
phone approval. Push verification remains deferred by the user.
