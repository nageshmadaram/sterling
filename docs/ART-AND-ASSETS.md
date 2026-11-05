# Art and assets: everything is Sterling's own

Sterling ships **no licensed or third-party visual, icon, illustration, sound or
font assets**, so no plan, fee or attribution is ever owed for them.
`scripts/asset_check.py` (also run by `frontend/tests/noThirdPartyAssets.test.ts`)
fails the build if any come back.

| What | Source | Where |
|---|---|---|
| Animated illustrations (31 loader scenes, startup screen) | **Sterling Clay**, original live 3D scenes rendered in the browser | `frontend/src/art/clay` |
| Icons (React app and TV/Radio players) | **Sterling Glyphs**, 175 original icons | `frontend/src/art/glyphs` |
| Echo and Space marks, phoenix emblem, app icons, favicons | Sterling originals | `frontend/src/art/glyphs/sets/media.json`, `frontend/public` |
| UI sounds | Synthesised in code with the Web Audio API (no audio files) | `frontend/src/services` |
| Profile avatars, empty-state drawings, dimensional drawings | Sterling hand-written SVG and procedural drawing | `frontend/src/components` |
| Fonts | The device's own system fonts (`system-ui`, `ui-monospace`); nothing bundled or fetched | `frontend/src/sdl/tokens.ts` |
| Emoji | The operating system's emoji font (text characters) | n/a |
| Theme names | Neutral Sterling names; no product or company names | `frontend/src/appearance/catalog.ts` |

Runtime content that users or broadcasters provide (profile photos, radio
station logos and TV channel logos fetched from their directories, track
artwork) belongs to its owners and is displayed, not shipped.

## Adding art
Read `docs/design/sterling-original-art.md` first. Design from the idea only:
never copy, trace or adapt another icon set or illustration, and never add a
brand logo.

## Open items (code libraries, no fees)
These are free code libraries whose licences ask only for a notice to be kept.
Replacing them is tracked separately:
- `lightweight-charts` (TradingView, Apache-2.0): chart engine; its attribution link stays visible.
- Hallmark theme colour tokens (MIT): notice kept in `frontend/src/appearance/hallmarkCatalog*.ts`.
- Dimensional drawing style (MIT): credit kept in the viewer.
- Mobile app (Expo) icons: Ionicons via `@expo/vector-icons` (MIT).
