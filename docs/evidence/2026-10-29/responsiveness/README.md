# Responsiveness execution evidence — 29 October 2026

See [report](../../../qa/2026-10-29/RESPONSIVENESS_REPORT.md).

The baseline, intermediate and final CPU samples retain their phase labels. `after.json` is an intermediate eight-view diagnostic; `kite-hotspots-published.json` follows the final changes. The synthetic formatting benchmark validates identical output and CPU cost, not whole-app or phone speed. Full frontend tests, focused ticker/readiness checks, browser cancellation/resume checks and build logs accompany source hashes.

The first new TV browser test failed because its fixture reassigned a constant cache; the corrected targeted Radio/TV repeat passes. The log is preserved rather than hidden. Other existing media cases passed.

Profiles use real read-only API traffic with non-admission writes blocked or preferences locally fulfilled. Private session files and browser trace ZIPs are excluded. SHA256SUMS covers all files except itself.
