# Sterling presentation `ca2098` acceptance (2026-11-12)

## Scope and immutable identity

- Publicly reported version: `ca2098cd95601a402bebb12292644f029884dd80`; public `GET /__sterling_web_health` returned HTTP 200 with this exact `release_commit`, and public `GET /sterling-build.json` identified the same commit.
- Running backend, as reported by the user's Ubuntu `sterling.sh status`: `56e9300fa23a6b33861dcb99431a8c5e3cf7f077`; web manager and local/Cloudflare release statuses both reported `ca2098` with compatibility verification. This is evidence supplied by the running host, not a direct broker-account reconciliation.
- Immutable Git comparison: no `backend/app/` changes from backend SHA to published SHA; TV/Radio HTML and `scripts/serve_frontend.mjs` blobs match; published Git source does not contain the newer MFA backend modification present on main.

## Tests executed against exact `ca2098` source

| Evidence | Result | Qualification |
| --- | --- | --- |
| `rail-explore-regression.spec.ts` Chromium | 3 passed | Correct generated `/media` assets from `npm run media:styles`; sandboxed iframe, deterministic inputs |
| TV/Radio recommendation and Explore WebKit | 2 passed in suite; third passed in isolated rerun | A prior WebKit browser-context closure occurred before page creation; not reproduced in isolation |
| Mobile WebKit: categories, fullscreen, iPhone controls | 4 passed in suite; remaining 2 passed individually | Intermittent WebKit context closures are test-environment instability, not a proven application defect |
| Public `/tv` and `/radio` in Chromium and WebKit | Four HTTP 200 responses; no page-level JavaScript errors observed at DOMContentLoaded | Unauthenticated direct navigation stayed at startup/loading; NOT proof of authorized playback or host hydration |
| Public release health and build identity | Exact `ca2098` for both | Public URL check; independent of localhost production verification |

The initial Chromium media-rail failures were INVALID test setup: source tree had not run `media:styles`, so `/media/discovery.js`, `/media/tv-discovery.js` and `/media/radio-tv-layout.js` were missing. Rerun with generated assets passed all three.

## Acceptance decision

**No reproducible functional TV/Radio defect proven by these tests.** Preserve the currently published `ca2098` frontend. Do not deploy older `56e9300` frontend over it. Release idempotency should return `ALREADY_DEPLOYED` only after actual backend/process, Git source, media file, public/local health and build identity checks pass. Newer `main` MFA backend Python is not promoted by that no-op.

## Outstanding acceptance

- Physical iPhone Safari fullscreen, touch, and media-controls acceptance on an authenticated session.
- Real TV and Radio streams (network/country-specific availability), account permissions, login/TOTP recovery, and broadcast EPG using authorized production accounts.
- Fresh broker-position and protective-order reconciliation against Zerodha; do not infer risk approval from media tests.
- Re-run actual Ubuntu host read-only release check to verify `ALREADY_DEPLOYED` and ensure zero service restarts. Cloud QA cannot execute systemd on the user's laptop.
