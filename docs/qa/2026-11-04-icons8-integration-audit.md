# Icons8 integration audit — 4 November 2026

Scope: every artifact under `frontend/src/components/icons8/`, its store,
services and callers. Question per artifact: is it genuine Icons8 content, is
it used, and what should change now that the account has a premium plan.

## Headline finding

Apart from Line Awesome (Icons8's open-source icon set), **nothing branded
"Icons8" was Icons8 content.** Loaders, illustrations, empty states and
"Moose" avatars were hand-drawn local SVGs; "Fugue" audio is a local
synthesiser. No Icons8 asset, API or CDN was referenced. The premium plan was
unused.

## Artifact by artifact

| Artifact | What it is | Genuine Icons8? | Status / action |
|---|---|---|---|
| `Icons8Loader.tsx` (944 lines) | 18 hand-drawn SVG scenes + 3–4 static quotes per workspace | No | **Replaced this PR.** Licensed animated illustrations + phrase dictionary, 4 display modes, shuffle/favourite. ~140 lines. |
| `loaderLibrary.ts` | — | Yes | **New.** 31 animated Icons8 illustrations (10 KITE, 10 Echo, 11 Space), all 3D styles, ids recorded for licensing. |
| `loaderPhrases.ts` | — | n/a | **New.** ~250 simple words and lines (about 70 each for KITE, Echo and Space), time-of-day lines, long-wait reassurance. KITE copy guarded by test against broker/order/price wording. |
| `LoaderPreferences.tsx` | — | n/a | **New.** Settings → Profile → Appearance: mode cards, Shuffle / One favourite, per-workspace favourite picker, live preview. |
| `Icons8Illustration.tsx` (303 lines) | Hand-drawn SVG "Ouch" motifs (empty orders, broker states…) | No | Follow-up: swap motifs for licensed static illustrations (same 3D family) via the ingest flow. |
| `Icons8StateView.tsx` | Empty/error state layout around `Icons8Illustration` | n/a | Keep layout; inherits the swap above. Used by `OrdersPane`, `UnifiedBacktestPane`. |
| `icons8Assets.ts` | 6 hand-drawn SVG "Moose studio" avatars | No | Follow-up: genuine Icons8 Moose/3D avatars need `get_illustration_png_url`; avatars are persisted to the profile, so keep rasterisation. |
| `Icons8Icon.tsx` (771 lines, 87 glyphs) | Glyph map; Line Awesome SVGs when enabled | Partly (Line Awesome) | Keep. Line Awesome is Icons8's MIT set, bundled under `public/vendor/line-awesome`. |
| `lineAwesomeCatalog.ts`, `lineAwesomeManifest.ts`, `LineAwesomeIcon.tsx` | Line Awesome index (1,393 names) | Yes | Keep. Lazy-loaded only in Appearance. |
| `icons8Audio.ts` | Web Audio oscillators labelled "Fugue" | No | Honest already (comment says so). Optional follow-up: licensed Fugue tracks are a separate Icons8 product. |
| `uxWriting.ts` | Button/error copy helpers | n/a | Unrelated to assets; unchanged. |
| `useIcons8Experience.ts` | Preferences store | n/a | Added `loaderMode`, `loaderVariety`, `loaderFavourites` with validation. |
| `scripts/serve_frontend.mjs` | Production gateway | n/a | **Bug fixed:** no `.webm`/`.webp` MIME types; with `nosniff` the new art would not have loaded in production. |

## Loader design

- **Assets.** Full-size Icons8 WebM (VP9 + alpha, 1200 px, up to 2.5 MB) is
  transcoded to 280 px / 20 fps VP9 + alpha (30–200 KB) plus a transparent
  WebP still (~8 KB). Library total 2.8 MB, but a loader fetches one file.
- **Browsers.** Chromium/Firefox play the alpha video. Safari and every iOS
  browser cannot show VP9 alpha, so they get the still with a gentle float.
  HEVC-with-alpha was not shipped because it could not be verified on Safari
  from Linux.
- **No repeats.** A per-workspace shuffle bag (localStorage) shows every
  animation once before any repeats, and never the same one twice in a row.
  Phrases are shuffled per mount and avoid the last one shown.
- **Workspace rule.** KITE → charts, money, desks; Echo → sound and music;
  Space → space, screens, movie night. Data/admin and astrology use their own
  words with KITE art.
- **Modes.** Illustration + words (default) · Illustration · Words · Simple
  spinner. Master Icons8 off ⇒ Simple. Illustrations off ⇒ Words (or Simple).
  Reduced motion ⇒ still frame, no rotation.
- **Variety.** Shuffle library (default) · One favourite per workspace.

## Adding to the library

```
scripts/icons8_loader_ingest.sh radio-vinyl ~/Downloads/vinyl.webm
```
then add the entry to `loaderLibrary.ts`. Tests fail if a listed file is
missing. Phrases: edit `loaderPhrases.ts`; tests enforce ≤ 8 words, no `!`/`?`
and the KITE wording guard.

## Follow-ups (not in this PR)

1. Licensed static illustrations for `Icons8Illustration` empty/error states.
2. Genuine Icons8 avatars for the profile picker.
3. Media player boot overlays (inside the TV/Radio sandboxes) still use their
   own spinner; they could load the same art via `/loaders/*`.
