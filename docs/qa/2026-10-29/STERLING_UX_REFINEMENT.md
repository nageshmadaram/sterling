# Sterling UX and media refinement — 29 October 2026

## Scope and evidence

The source inventory covers 173 interactive React artifacts (779 button sites,
341 input sites, 16 forms, 25 dialogs), plus hosted and standalone TV/Radio
HTML. See `ux-inventory.json` for the artifact list. These are source counts,
not a claim that every possible state has been visually certified.

Browser checks exercise the actual KITE shell and top-level pages at 390px
and 1440px in GPT light/dark. The API fixture deliberately returns unavailable
responses for unprovided trading data, so these captures cover navigation,
empty/error states and layout rather than live trading correctness. The media
suite uses real sandboxed documents and a controlled native audio fixture.

## Findings and implemented solutions

| Finding | Why it matters | Implemented solution |
| --- | --- | --- |
| TV manifest and decoded-frame waits were consecutive | Dead streams could consume both delays before fallback | One progress-aware deadline per source: 8 seconds idle, 20 seconds maximum, cleared on actual playback |
| TV backup HLS inherited unbounded-looking retry behavior | Backup playback could leave users waiting without an actionable result | Explicit network retry limits, source timeout, and retry prompt |
| TV started with an automatically selected variant | Initial bandwidth estimation could select an expensive first rendition | Start at the lowest manifest level; retain automatic adaptation afterward |
| Radio tuning retained the prior native source until assignment | Previous network/media work could overlap the next station | Pause, remove source, and release the element before opening the next source |
| Radio inherited HLS retry defaults | A failed primary could take multiple network attempts before backup | Explicit manifest/level/fragment retry limits and progress-aware 8-second idle / 20-second overall watchdog |
| Radio boot station bypassed the watchdog | A pending boot marker could suppress fallback indefinitely | Watchdog now runs during boot; autoplay rejection still sets userPaused |
| Radio always retried the primary on repeat visits | A known working backup was needlessly delayed | Remember successful source in memory and try it first; evict it when it fails |
| Rapid switching could encounter interrupted play promises | Browser AbortError does not establish a broken broadcaster | Ignore interrupted old/current load promises; preserve generation guards |
| Autoplay rejection had no visible action | The player looked idle with no explanation | Visible Tap to play action without changing the user's mute setting |
| KITE lacked a built-in GPT option | A favourite-only palette is hard to discover | GPT alongside Light/Dark in the KITE account and theme menus and appearance gallery |
| Theme overrides could extend beyond KITE | A KITE experiment must not restyle TV/Radio/Administration | Workspace-aware token application; GPT deactivates outside KITE and restores on return |
| Pane borders used literal pale grey | Dark palettes had conspicuous light outlines | Semantic border tokens; GPT uses consistent pane/header/control/dialog treatment |
| Theme menu lacked arrow-key navigation | Keyboard users could not navigate it like a menu | Initial selected focus, arrows, Home/End, Escape and focus restoration |
| Dashboard used viewport breakpoints inside narrow desktop docks | Balance cards clipped in a wide monitor's narrow centre pane | Container queries respond to the actual dashboard width |
| Watchlist count and search competed for width | Count wrapped vertically in a narrow dock | Shrinkable search field and a non-wrapping count |
| Radio Liked list excluded the playing station | Saving the current station appeared to do nothing | Exclude current station only from suggested queue, retain it in Liked/Recent |
| Broker account empty state depended on optional count | A legitimate empty array could produce a blank page | Use array length; account-load failures have a retry action |
| Appearance gallery hardcoded its palette count | Adding a theme made the help text inaccurate | Derive count from the catalogue |

GPT applies neutral surfaces, readable text ramps, consistent corners, quiet
shadows, pane headers, settings navigation, focus rings, touch targets, numeric
alignment and reduced-motion handling. Trading buy/sell/status colours remain
semantic. Existing Light/Dark and saved presets remain available.

## Integration

Merged every previously unmerged local/origin history into dev. Conflicting
older guide, shortcut and mobile-control implementations were superseded by
the newer behavior already on main. No force pushes are required. Generated
standalone documents are rebuilt from canonical templates and local assets.
The separate `sterling-v2` remote is a different repository and is excluded
from Sterling origin branch synchronization.

## Limits

No deployment is performed by these changes. Browser fixtures do not prove
real broadcaster availability, public-network time to first decoded frame,
broker order execution, all authenticated account permissions, or every
possible chart/modal/data state. A complete product-wide visual certification
still requires those live states; this report does not label the whole product
production-ready based on static inventory or fixture screenshots alone.

Representative upstream probes returned HTTP 200 but required approximately
5.2 seconds (TV playlist), 5.7 seconds (AIR playlist), and 6.4 seconds (SomaFM
first audio bytes) from this environment. These are one-shot network probes,
not browser-decoding benchmarks. They justified retaining an 8-second request
budget, renewing the idle deadline on manifest/level progress, and capping the
entire attempt at 20 seconds. Failed endpoints have zero internal HLS retries;
working streams are not discarded merely because startup has multiple steps.

## Validation results

- Full frontend suite: **287 files, 2,594 tests passed**.
- Media browser suite: **60 passed**; subsequent playback-focused run: **6 passed**.
- GPT browser matrix: **4 passed**, enumerating top-level KITE pages in light/dark at phone/desktop widths; persistence and workspace scope included.
- Production TypeScript/Vite build passed. Existing large-chunk warning remains.
- Gateway test passed. Standalone-export determinism is included in unit coverage.
- Logs, selected screenshots and upstream probe results: `docs/evidence/2026-10-29/gpt-refinement/`.

The final integration also includes the concurrent upstream mobile scroll and
artwork scheduling changes. The combined build and 10 focused playback,
scrolling, and radio-layout browser checks passed.
