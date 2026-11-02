# Dimensional drawings in Themes & Appearance

The repository [enesozturk/dimensional-drawing](https://github.com/enesozturk/dimensional-drawing)
provides agent workflows for component architecture sheets and an animated
exploded-view film. Sterling exposes that workflow as **Dimensional drawings**
inside **Settings → Experience → Themes & appearance**. It adds a drawing tool;
it does not add or replace a theme. The tool is independent of the optional
Enhanced interface setting.

## Drawing workflow

Select **Open dimensional drawings**, then choose a workspace card, the shared
settings control, a live theme preview card, or a rendered component by CSS
selector. Named reference specimens use the real shared React components in an
inert, unmodified measurement area. The theme card and selector modes inspect
existing DOM. Opening the viewer never invokes broker operations or changes
appearance preferences.

The viewer reads computed CSS sizes, padding, gaps, borders, radii and shadow
geometry. Child boxes become neutral architecture slots; labels, field values,
trading copy and account content are not copied. Document zoom is removed from
child-coordinate measurements. Missing/ambiguous values stay **[TBD]**, including
viewport keep-out, percentage radii, asymmetric borders and complex shadows.
Geometry is sampled after layout and font readiness, and refreshed on resize or
request. A source path accompanies known specimens; custom DOM selections keep
source attribution unknown instead of inventing a source file.

The monochrome sheet contains a title block, notes, plan view, dimensions,
variable/formula tables, shadow envelope, exploded layers, nested-corner detail
and an explicitly unknown viewport-placement view. Dimensions are CSS pixels;
sheets and exploded Z gaps are schematics, not physical 1:1 manufacturing plans.
The complete source path and measurements also appear in SVG metadata.

## View, animate and export

Zoom controls and a keyboard-scrollable sheet support inspection on narrow
screens. The variable table offers a text equivalent to the drawing. The modal
traps focus, makes the application inert and restores the opening control on
close. A selector error stays inline and returns focus to the selector field.

Playback follows the upstream choreography: header close-up, plan reveal,
layers lifting, pullback to the full sheet, then hold. It is an **11-second**
seekable film whose frame renderer is a pure function of time. It starts paused;
OS reduced-motion preferences disable playback while allowing manual frame
inspection. Closing the viewer cancels animation and measurement observers.

- **Export SVG**: self-contained, full static sheet with embedded styles.
- **Export HTML + motion**: offline sheet with the same seekable animation and
  reduced-motion behavior. No fonts, scripts, credentials or CDN access required.
- **Export measurements**: JSON of geometry and source attribution, without
  component text or input values.

The runtime drawing module is lazy-loaded only when the tool is opened. The
existing theme gallery, theme selection and interface toggle keep their existing
responsibilities.

## Local MP4 rendering

The repository's optional headless workflow is supported by a local renderer.
Install Chromium for Playwright and ffmpeg with libx264 support, then use an HTML
sheet exported from the tool:

```sh
cd frontend
npm run drawings:render -- --input /path/component-sheet.html --out /path/film.mp4
```

The default is 11 seconds at 30 fps and 1920×1080. Use `--fps 60` for a 60 fps
film; `--duration` accepts a positive value up to 11 seconds. With a system
Chromium, set `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium`.
The renderer blocks all network requests, pipes PNG frames into ffmpeg, and
refuses to replace an existing output unless `--overwrite` is supplied. Encoding
runs locally through this command; the browser tool exports HTML/SVG/JSON rather
than claiming to encode MP4 in the browser.

## Validation and attribution

Unit tests verify zoom normalization, measured values and formulas, explicit
unknowns, content exclusion, escaping and deterministic backward seeking.
Browser tests navigate through the actual settings UI, compare exported numbers
with live computed styles, switch subjects, validate selectors, exercise offline
HTML motion, audit the dialog with axe, check focus recovery/reduced motion and
confirm unchanged theme preferences. They cover desktop/mobile in Light, Dark
and Europe with intercepted APIs.

The headless path was exercised with a real exported sheet: H.264, 1920×1080,
132 frames at 12 fps, **11.000 seconds**, verified with ffprobe. This is a local
render, not a deployment or a claim of physical-device/browser certification.

Visual conventions and motion choreography are inspired by Enes Ozturk's MIT
project. Its license is retained in
[dimensional-drawing-LICENSE.txt](../third-party/dimensional-drawing-LICENSE.txt).

Recorded final checks: production build and TypeScript passed; **237 focused
component tests passed**; the combined browser matrix reported **67 passed,
1 intentional skip**. All **8 drawing journeys also passed against the compiled
production build**, including executing the exported HTML frame renderer.
Use `GUIDELINES_PREVIEW=1` with the drawing Playwright tests after `npm run build`
to reproduce the production check. The CI workflow includes that check and
retains its output separately from the complete browser matrix.
