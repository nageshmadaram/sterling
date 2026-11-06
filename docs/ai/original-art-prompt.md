# Prompt: design 175 original icons and 31 animated 3D scenes

Copy everything below the line into any capable AI. It is self-contained: it needs no knowledge of the Sterling codebase, and it includes the exact rendering engine code and a preview page.

---

You are a senior icon designer and real-time graphics artist. Your job is to create ORIGINAL artwork for an app called Sterling, a trading terminal with two media players: "Echo" (radio) and "Space" (TV). The artwork replaces licensed assets, so it must be 100% original. Deliver exactly the files and formats specified. Work through everything, check your own output, and do not stop early.

## 0. Originality rule (most important)

- Design every item from the IDEA only ("a gear", "a rocket"). Never reproduce, trace, recall, approximate or adapt drawings or path data from any icon or illustration library: Icons8, Line Awesome, Font Awesome, Material Icons/Symbols, Feather, Lucide, Heroicons, Ionicons, Tabler, Phosphor, Bootstrap Icons, Remix, etc. If you notice you are reproducing a coordinate sequence you have seen before, stop and construct the shape yourself from simple geometry.
- No brand logos or look-alikes (Spotify, YouTube, Netflix, Apple, Google, ...).
- Universal primitives (a plus, a check, a triangle) are fine, but draw them yourself on the grid below.

---

## PART A: 169 new original icons ("Sterling Glyphs"), plus 6 finished ones

### A1. Drawing rules (every icon, no exceptions)
- Canvas: `viewBox="0 0 24 24"`. Live area 2..22 (keep 2 units of padding). Visually centre each icon.
- Outline style: stroke width 1.75, `stroke-linecap="round"`, `stroke-linejoin="round"`, no fill.
- Small solid details (dots, play triangles, filled variants) go in `fill` paths, drawn in the current colour.
- Rectangles use corner radius 2.5. "Circle" icons use a circle of r=9 centred at (12,12). Arrowheads are open 90° chevrons, 3.5 units long.
- All coordinates on a 0.5 grid. Use SVG path syntax (M, L, H, V, C, A, Z, relative forms allowed).
- Every icon must read clearly at 16px and 24px, match the others in visual weight and size, and be distinct from every other icon.
- Names ending `-filled` are solid versions of the outline icon with the same name minus `-filled`.

### A2. Output format
One JSON file per set: an object mapping icon name to `{"stroke": [path d strings], "fill": [path d strings]}`. Omit empty arrays. Include exactly the listed names, spelled exactly, with no extras. Here is the finished reference set `core.json`; match its style:

```json
{
  "home": { "stroke": ["M4 10.5 12 4l8 6.5", "M6 9v9.5A1.5 1.5 0 0 0 7.5 20h9a1.5 1.5 0 0 0 1.5-1.5V9", "M10 20v-5.5h4V20"] },
  "search": { "stroke": ["M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 1 0 0-13z", "M15.5 15.5 20 20"] },
  "play": { "fill": ["M8 5.2v13.6a1 1 0 0 0 1.5.86l11-6.8a1 1 0 0 0 0-1.72l-11-6.8A1 1 0 0 0 8 5.2z"] },
  "plus": { "stroke": ["M12 5v14", "M5 12h14"] },
  "check": { "stroke": ["M5 12.5 9.5 17 19 7"] },
  "close": { "stroke": ["M6.5 6.5l11 11", "M17.5 6.5l-11 11"] }
}
```

To render an icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">` + `<path d=…/>` for each stroke + `<path d=… fill="currentColor" stroke="none"/>` for each fill.

### A3. Self-check
Build an HTML or SVG contact sheet of each set beside `core.json`, at 24px and 96px, and look at it. Fix anything blurry, unbalanced, too heavy or light, ambiguous, or similar to another icon. Repeat until every icon is excellent.

### A4. The icons (name: idea)
### Set `nav` → file `nav.json`
- dashboard (4 rounded tiles)
- signals (radar sweep / broadcasting arcs from a dot)
- watchlist (eye over list lines)
- terminal (rounded window with > prompt and underscore)
- replay (circular arrow around a play triangle)
- astro (ringed planet with a star)
- pcr (balance scale)
- orders (clipboard with lines)
- holdings (briefcase)
- positions (stacked layers with a check or target)
- more (2x2 dots/rounded squares)
- data (database cylinder)
- backtest (chart line with a clock)
- settings (cog with 6-8 teeth)
- connect (plug)
- help (question mark in circle)
- release-notes (document with lines and a small star)
- pr-report (two branches merging)
- kite (diamond kite with tail)
- radio (radio with antenna and dial)
- tv (screen with stand)
- command (rounded square with a sparkle/prompt)
- workspace-switch (two overlapping squares with arrows)
- logout (door with arrow out)
- user (head and shoulders)
- users (two people)
- lock (padlock)
- shield (shield)
- bell
- bell-off
- calendar
- clock
- timer (stopwatch)
- history (clock with counter-clockwise arrow)
- globe
### Set `layout` → file `layout.json`
- minimize (line at bottom)
- maximize (square)
- restore (two offset squares)
- half (square split vertically, one half filled lightly via fill path)
- fullscreen (four outward corners)
- exit-fullscreen (four inward corners)
- grid (3x3 dots or squares)
- list (three lines with dots)
- menu (three lines)
- kebab (three vertical dots)
- ellipsis (three horizontal dots)
- chevron-up
- chevron-down
- chevron-left
- chevron-right
- caret-up (small filled triangle up)
- caret-down
- arrow-up
- arrow-down
- arrow-left
- arrow-right
- arrow-up-right
- move-up (arrow up to a line)
- move-down (arrow down to a line)
- external (box with arrow out of corner)
- resize-grip (diagonal grip lines in corner)
- layers (stacked diamonds)
- sort (up and down arrows)
- filter (funnel)
- sliders (three horizontal sliders with knobs)
- refresh (two circular arrows)
- rotate (single circular arrow)
- download (arrow into tray)
- upload (arrow out of tray)
- link (two chain links)
- pin (push pin)
- unpin (push pin with slash)
- drag-handle (6 dots)
### Set `trading` → file `trading.json`
- chart (line chart rising on axes)
- candlestick (three candles with wicks)
- bars (bar chart)
- pie (pie with one slice out)
- area-chart (filled-looking area under a line, use stroke outline)
- indicator (wave with a marker dot)
- crosshair (circle with cross ticks)
- depth (order book ladder: stepped bars left/right)
- option-chain (two columns of rows linked)
- basket (shopping basket)
- wallet
- coins (stacked coins)
- trend-up (zigzag arrow up)
- trend-down (zigzag arrow down)
- activity (pulse/heartbeat line)
- bolt (lightning)
- sparkles (one big and one small four-point star)
- target (concentric circles with dot)
- calculator
- receipt (receipt with zigzag bottom)
- package (box)
- percent
- rupee (₹ symbol drawn as strokes)
- flag
- scale-up (expand arrows diagonal)
### Set `status` → file `status.json`
- info (i in circle)
- alert (exclamation in rounded triangle)
- alert-circle (exclamation in circle)
- check-circle
- x-circle
- plus-circle
- minus-circle
- trash
- pencil
- copy (two overlapping rounded rects)
- eye
- eye-off
- star
- star-filled (fill)
- heart
- heart-filled (fill)
- thumbs-up
- thumbs-up-filled (fill)
- bookmark
- bookmark-filled (fill)
- send (paper plane)
- mail
- photo (picture frame with mountain and sun)
- palette (paint palette)
- sun
- moon
- contrast (half-filled circle)
- ruler
- lightbulb
- key
- fingerprint
- sign-in (arrow into door)
- qr (simple 3-finder QR pattern)
- share (three connected nodes)
### Set `media` → file `media.json`
- pause (two rounded bars, filled)
- skip-next (play + bar, filled)
- skip-previous (bar + play left, filled)
- forward (two triangles right, filled)
- backward (two triangles left, filled)
- shuffle (crossing arrows)
- repeat (loop arrows)
- volume (speaker with two waves)
- volume-low (speaker with one wave)
- volume-off (speaker with x)
- music (beamed notes)
- headphones
- speaker (box speaker with cone)
- radio-tower (mast with signal arcs)
- podcast (microphone in arcs)
- mic (microphone)
- drum
- play-circle (circle with play triangle filled)
- queue (list with play triangle)
- captions (rounded rect with CC strokes)
- pip (screen with small inner rect filled)
- pip-alt (small rect bottom-right outside arrow)
- theatre (wide rounded rect)
- equalizer (three vertical sliders)
- compass
- compass-filled (fill needle variant)
- cast (screen with signal arcs in corner)
- live (dot in two rings)
- film (film strip)
- ticket
- delisted (list with minus)
- added (list with check)
- playlist-add (list with plus)
- sleep-timer (crescent moon with small clock hands)
- surprise (die with dots)
- echo-mark (ORIGINAL Sterling Echo radio mark: concentric arcs around a dot inside a rounded square)
- space-mark (ORIGINAL Sterling Space TV mark: a screen with a small orbit ring)

---

## PART B: 31 original animated 3D scenes ("Sterling Clay")

The scenes are rendered LIVE in the browser by a raymarching (signed-distance-field) engine. You write a small GLSL function per scene; the engine provides the lighting, soft shadows, ambient occlusion, a soft floor shadow, tone mapping and a transparent background. The look is soft modelling clay: chunky, rounded, pastel and friendly.

### B1. What you write
For each scene, one TypeScript file exporting a `ClaySceneDef`:

```ts
export interface ClaySceneDef {
  id: string;                       // as listed in B6, unchanged
  workspace: 'kite' | 'radio' | 'tv';
  title: string;                    // as listed in B6
  glsl: string;                     // GLSL ES 3.00 defining sceneMap (and optional sceneColor)
  materials: { color: string; gloss?: number; glow?: number }[]; // max 12; index = material id
  customColor?: boolean;            // true if glsl also defines sceneColor
  camera?: { position?: [number, number, number]; target?: [number, number, number]; fov?: number }; // defaults [0,1.2,6], [0,0.3,0], 30
  floor?: number;                   // y of the invisible shadow-catching floor, default -1
  loop?: number;                    // loop length in seconds, default 6
  still?: number;                   // time of the most readable frame (used for reduced motion), default 0.6
}
```

- `glsl` must define `vec2 sceneMap(vec3 p, float t)`, returning (signed distance, material index as a float). It may also define `vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t)` for printed details (grids, stripes, dots), in which case set `customColor: true`.
- `t` runs from 0 to `loop` and wraps. Make motion seamless: use `t * TAU / loop` inside sin/cos.
- `color` is a hex colour from the palette (B3) or a theme role: `'accent'`, `'accent-soft'`, `'up'`, `'down'`, `'ok'`, `'warn'`, `'critical'`, `'info'`. `gloss` is 0 (chalky) to 1 (polished), default 0.25. `glow` is 0 to 1, for self-lit screens, LEDs and flames.
- File header: `import { CLAY } from '../../palette';` and `import type { ClaySceneDef } from '../../types';`

### B2. Helpers available inside your GLSL
`PI, TAU, rot2(a) (mat2), saturate(x), ease(x), wave(t, speed)`; shapes `sdSphere(p,r)`, `sdEllipsoid(p,r3)`, `sdRoundBox(p,halfSize3,r)`, `sdBox(p,halfSize3)`, `sdCylinder(p,r,halfHeight,edge)` (vertical), `sdCapsule(p,a,b,r)`, `sdTorus(p,R,r)` (in the xz plane), `sdCone(p,r,h)` (apex at origin pointing +y), `sdPanel(p,halfSize2,halfDepth,cornerR)` (rounded rect extruded on z); operators `smin(a,b,k)`, `smax(a,b,k)`, `opU(vec2 a, vec2 b)` (union keeping the material), `opShell(d,thickness)`. The exact engine code is in B7.

### B3. Palette
```ts
/**
 * The Sterling Clay house palette: soft, slightly warm pastels that read as
 * modelling clay under the shared lighting. Scenes pick from these (or from
 * theme roles such as 'accent') so every illustration belongs to one family.
 */
export const CLAY = {
  paper: '#f3efe9',
  cream: '#fbf6ee',
  white: '#ffffff',
  fog: '#dfe3ea',
  stone: '#c9c3ba',
  slate: '#7b8494',
  ink: '#353a46',
  night: '#20263a',
  mint: '#8fd3b5',
  green: '#4dbb87',
  coral: '#f08a7e',
  red: '#e2574c',
  peach: '#f5b48a',
  orange: '#f28c3b',
  lemon: '#f7d774',
  gold: '#e9b949',
  sky: '#8ec5f0',
  blue: '#4f8ee8',
  teal: '#3d7d86',
  aqua: '#6fd0d3',
  lilac: '#b7a6f0',
  violet: '#7b61d1',
  pink: '#f3a6c8',
} as const;
```

### B4. Art direction and quality bar
- One hero object, 5-15 parts, all edges rounded (radius >= 0.04), chunky friendly proportions, instantly recognisable at 96px.
- Pastel palette, one or two accents. Use `glow` for screens and lights.
- Framing: centred, filling 65-80% of the square, nothing cropped, 3/4 view from slightly above.
- Motion: one calm primary motion (bob, spin, pulse, grow, sweep) plus at most one secondary. Seamless loop. Nothing frantic.
- It must also look right on a dark background (the background is transparent).
- Performance: keep `sceneMap` cheap: at most about 25 primitive evaluations per call, loops of at most 6 iterations, and a bounding-sphere early-out for detailed sub-parts.

### B5. Reference: a finished scene (match this quality and these conventions)
```ts
import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A soft clay chart window whose candles breathe up and down. */
export const kiteCandles: ClaySceneDef = {
  id: 'kite-candles',
  workspace: 'kite',
  title: 'Candlestick chart',
  loop: 6,
  still: 1.2,
  floor: -1.15,
  camera: { position: [1.7, 1.2, 7.4], target: [0, 0.0, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.paper, gloss: 0.2 },  // 0 window body
    { color: CLAY.cream, gloss: 0.1 },  // 1 screen
    { color: CLAY.mint, gloss: 0.45 },  // 2 rising candle
    { color: CLAY.coral, gloss: 0.45 }, // 3 falling candle
    { color: CLAY.stone, gloss: 0.2 },  // 4 wicks
    { color: 'accent', gloss: 0.5 },    // 5 window dot / trend line
  ],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  vec3 q = p;
  q.xz = rot2(-0.18) * q.xz;
  // Window body and inset screen.
  vec2 res = vec2(sdPanel(q - vec3(0.0, 0.0, 0.0), vec2(1.45, 1.05), 0.12, 0.18), 0.0);
  res = opU(res, vec2(sdPanel(q - vec3(0.0, -0.08, 0.1), vec2(1.28, 0.82), 0.03, 0.1), 1.0));
  // Three title-bar dots.
  for (int i = 0; i < 3; i++){
    vec3 d = q - vec3(-1.18 + float(i) * 0.2, 0.88, 0.13);
    res = opU(res, vec2(sdSphere(d, 0.055), 5.0));
  }
  // Five candles: bodies and wicks rise and fall on their own phase.
  for (int i = 0; i < 5; i++){
    float fi = float(i);
    float x = -0.9 + fi * 0.45;
    float up = mod(fi, 2.0) < 0.5 ? 1.0 : 0.0;
    float y = -0.22 + 0.12 * sin(t * TAU / 6.0 + fi * 1.3) + fi * 0.07;
    float hgt = 0.26 + 0.08 * sin(t * TAU / 3.0 + fi);
    vec3 c = q - vec3(x, y, 0.22);
    float body = sdRoundBox(c, vec3(0.1, hgt, 0.08), 0.06);
    float wick = sdCapsule(c, vec3(0.0, -hgt - 0.2, 0.0), vec3(0.0, hgt + 0.2, 0.0), 0.022);
    res = opU(res, vec2(body, up > 0.5 ? 2.0 : 3.0));
    res = opU(res, vec2(wick, 4.0));
  }
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 1.0){
    // Faint printed grid on the screen.
    vec3 q = p; q.xz = rot2(-0.18) * q.xz;
    vec2 g = abs(fract(q.xy * 4.0) - 0.5);
    float line = 1.0 - smoothstep(0.44, 0.48, max(g.x, g.y));
    return mix(base * 0.9, base, line);
  }
  return base;
}
`,
};
```

### B6. The 31 scenes (`kite-candles` is already done)
| id | file | export name | brief |
|---|---|---|---|
| `kite-candles` | `kite/candles.ts` | `kiteCandles` | (done: reference above) |
| `kite-money` | `kite/money.ts` | `kiteMoney` | Coins and pie chart: a chunky stack of gold coins beside a short 3D pie-chart disc; one coin drops onto the stack each loop. |
| `kite-dashboard` | `kite/dashboard.ts` | `kiteDashboard` | Analytics dashboard: a tilted clay monitor/tablet with three small floating cards in front (a mini bar chart, a ring gauge, a line) gently floating at different phases. |
| `kite-pixel` | `kite/pixel.ts` | `kitePixel` | Retro chart terminal: a chunky retro CRT computer whose glowing screen (use glow + customColor) shows a stepped pixel line chart that grows across the screen and resets. |
| `kite-glass-bars` | `kite/glass-bars.ts` | `kiteGlassBars` | Glass growth bars: four pale, glossy (high gloss, very light tints) rounded bars on a base plate rising in sequence, with a small upward arrow above the tallest. |
| `kite-cash` | `kite/cash.ts` | `kiteCash` | Cash and coins: a neat stack of rounded banknote slabs with a paper band (customColor band) and two coins hopping beside it. |
| `kite-safe` | `kite/safe.ts` | `kiteSafe` | Vault: a chunky rounded safe with a big round combination dial that turns back and forth and a handle; small hinges. |
| `kite-pyramid` | `kite/pyramid.ts` | `kitePyramid` | Growth pyramid: a step pyramid of 3-4 rounded slabs in graded pastel colours with an upward arrow bobbing on top. |
| `kite-pie-arrow` | `kite/pie-arrow.ts` | `kitePieArrow` | Pie chart and arrow: a 3D pie chart (cylinder split into 3 coloured wedges) with one wedge sliding out and back, and a curved arrow rising beside it. |
| `kite-analytics-app` | `kite/analytics-app.ts` | `kiteAnalyticsApp` | Analytics app: a rounded smartphone standing at an angle, its screen (glow) showing chart cards; a small card slides up and out of the screen on loop. |
| `radio-player` | `radio/player.ts` | `radioPlayer` | Music player: a friendly retro portable radio/boombox with two speaker cones that pulse, a dial and a telescopic antenna. |
| `radio-wave` | `radio/wave.ts` | `radioWave` | Sound wave: a row of 7 rounded capsule bars on a soft base forming an equaliser wave that travels left to right. |
| `radio-notes` | `radio/notes.ts` | `radioNotes` | Music note: two beamed eighth notes (rounded heads, stems, beam) bobbing and tilting playfully. |
| `radio-speaker` | `radio/speaker.ts` | `radioSpeaker` | Smart speaker: a soft cylindrical smart speaker with fabric-like top (customColor dots) and a glowing ring that breathes. |
| `radio-headphones` | `radio/headphones.ts` | `radioHeadphones` | Headphones: chunky over-ear headphones with thick cushions and headband, slowly turning a little left and right. |
| `radio-glass-note` | `radio/glass-note.ts` | `radioGlassNote` | Glass note: a single large glossy music note (very light tint, high gloss) floating with two small sparkles orbiting. |
| `radio-guitarist` | `radio/guitarist.ts` | `radioGuitarist` | Guitarist: an ORIGINAL cute round blob character (sphere head with simple dot eyes, capsule body) holding a little guitar and strumming (arm swings). |
| `radio-studio` | `radio/studio.ts` | `radioStudio` | Studio desk: a small desk with a microphone on a boom arm, a mixer with 3 sliders moving up and down, and an ON AIR lamp (glow) that blinks softly. |
| `radio-megaphone` | `radio/megaphone.ts` | `radioMegaphone` | Megaphone: a chunky megaphone with handle, with 2-3 sound rings (thin tori) expanding and fading out of the bell. |
| `radio-robot` | `radio/robot.ts` | `radioRobot` | Speaker buddy: an ORIGINAL cute little robot whose body is a speaker box (cone face), with a small antenna with a glowing tip, bouncing to a beat. |
| `tv-rocket` | `tv/rocket.ts` | `tvRocket` | Rocket: a chubby rocket with round window and three fins, flickering flame (glow), bobbing, with 2-3 tiny star twinkles. |
| `tv-ufo` | `tv/ufo.ts` | `tvUfo` | UFO: a flying saucer with a glass-like dome and a ring of lights (glow) that chase around the rim, hovering and tilting. |
| `tv-console` | `tv/console.ts` | `tvConsole` | Handheld console: a rounded handheld game console with a glowing screen, a D-pad and two buttons; screen content gently changes colour. |
| `tv-joystick` | `tv/joystick.ts` | `tvJoystick` | Joystick: an arcade joystick on a rounded base, the ball-top stick tilting around, plus one button that presses down. |
| `tv-satellite` | `tv/satellite.ts` | `tvSatellite` | Satellite: a satellite body with two solar panel wings (customColor cell grid) and a small dish, slowly rotating. |
| `tv-satellite-dish` | `tv/satellite-dish.ts` | `tvSatelliteDish` | Orbiter: a small pastel planet with a ring, and a tiny probe/moon orbiting it. |
| `tv-arcade` | `tv/arcade.ts` | `tvArcade` | Arcade cabinet: a chunky arcade cabinet with a glowing screen (glow), a joystick and buttons on the control deck. |
| `tv-popcorn` | `tv/popcorn.ts` | `tvPopcorn` | Popcorn and drink: a striped popcorn bucket (customColor stripes) overflowing with popcorn puffs that hop, next to a soda cup with a straw. |
| `tv-cinema-snacks` | `tv/cinema-snacks.ts` | `tvCinemaSnacks` | Cinema snacks: a pair of chunky 3D cinema glasses resting against a soda cup, with a candy box; the glasses lenses shimmer. |
| `tv-ticket` | `tv/ticket.ts` | `tvTicket` | Movie ticket: a thick rounded admission ticket with notched edges and a perforated stub (customColor dashes), floating and gently flipping. |
| `tv-couch` | `tv/couch.ts` | `tvCouch` | Couch and screen: a small sofa facing a TV screen on a stand; the screen glow flickers like a film playing. |

Each scene's `workspace` is the id prefix and its `title` is the brief text before the colon.

### B7. Engine code (exact) and a preview page
The engine assembles each scene's shader as `PRELUDE + SATURATE3 + sceneGlsl + POSTLUDE`, replacing `${CUSTOM_COLOR}` with `base = sceneColor(float(m), p, n, base, uTime);` when `customColor` is true, or with nothing otherwise. It draws a full-screen triangle with uniforms: `uRes` (pixels), `uTime` (t), `uCamPos`, `uCamTarget`, `uFov`, `uFloor`, `uColor[12]` (LINEAR rgb, i.e. sRGB hex converted with the standard sRGB-to-linear curve), `uGloss[12]`, `uGlow[12]`, `uDark` (1.0 on dark backgrounds). Output is premultiplied alpha.

PRELUDE:
```glsl
#version 300 es
precision highp float;
uniform vec2 uRes;
uniform float uTime;
uniform vec3 uCamPos;
uniform vec3 uCamTarget;
uniform float uFov;
uniform float uFloor;
uniform vec3 uColor[12];
uniform float uGloss[12];
uniform float uGlow[12];
uniform float uDark;
out vec4 fragColor;

#define PI 3.14159265
#define TAU 6.28318531

mat2 rot2(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
float saturate(float x){ return clamp(x, 0.0, 1.0); }
float ease(float x){ x = saturate(x); return x * x * (3.0 - 2.0 * x); }
/** 0..1..0 over one loop; handy for bobbing and breathing. */
float wave(float t, float speed){ return 0.5 - 0.5 * cos(t * speed); }

float sdSphere(vec3 p, float r){ return length(p) - r; }
float sdEllipsoid(vec3 p, vec3 r){ float k0 = length(p / r); float k1 = length(p / (r * r)); return k0 * (k0 - 1.0) / k1; }
float sdRoundBox(vec3 p, vec3 b, float r){ vec3 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r; }
float sdBox(vec3 p, vec3 b){ vec3 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0); }
/** Vertical capped cylinder, radius r, half-height h, edge rounding e. */
float sdCylinder(vec3 p, float r, float h, float e){ vec2 d = vec2(length(p.xz) - r + e, abs(p.y) - h + e); return min(max(d.x, d.y), 0.0) + length(max(d, 0.0)) - e; }
float sdCapsule(vec3 p, vec3 a, vec3 b, float r){ vec3 pa = p - a, ba = b - a; float h = saturate(dot(pa, ba) / dot(ba, ba)); return length(pa - ba * h) - r; }
/** Torus in the xz plane. */
float sdTorus(vec3 p, float R, float r){ vec2 q = vec2(length(p.xz) - R, p.y); return length(q) - r; }
/** Cone with apex at the origin pointing +y, base radius r at y=-h. */
float sdCone(vec3 p, float r, float h){ vec2 q = vec2(r, -h); vec2 w = vec2(length(p.xz), p.y); vec2 a = w - q * saturate(dot(w, q) / dot(q, q)); vec2 b = w - q * vec2(saturate(w.x / q.x), 1.0); float k = sign(q.y); float d = min(dot(a, a), dot(b, b)); float s = max(k * (w.x * q.y - w.y * q.x), k * (w.y - q.y)); return sqrt(d) * sign(s); }
/** Rounded 2D box extruded along z by half-depth d. */
float sdPanel(vec3 p, vec2 size, float d, float r){ vec2 q = abs(p.xy) - size + r; float d2 = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; vec2 w = vec2(d2, abs(p.z) - d); return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)); }

float smin(float a, float b, float k){ float h = saturate(0.5 + 0.5 * (b - a) / k); return mix(b, a, h) - k * h * (1.0 - h); }
float smax(float a, float b, float k){ return -smin(-a, -b, k); }
/** Union of (distance, material) pairs. */
vec2 opU(vec2 a, vec2 b){ return a.x < b.x ? a : b; }
/** Hollow shell of thickness th. */
float opShell(float d, float th){ return abs(d) - th; }
```
SATURATE3:
```glsl
vec3 saturate3(vec3 x){ return clamp(x, vec3(0.0), vec3(1.0)); }
```
POSTLUDE:
```glsl
vec2 mapAll(vec3 p){ return sceneMap(p, uTime); }

vec3 calcNormal(vec3 p){
  const vec2 k = vec2(1.0, -1.0);
  const float e = 0.0008;
  return normalize(k.xyy * mapAll(p + k.xyy * e).x + k.yyx * mapAll(p + k.yyx * e).x +
                   k.yxy * mapAll(p + k.yxy * e).x + k.xxx * mapAll(p + k.xxx * e).x);
}

float softShadow(vec3 ro, vec3 rd, float mint, float maxt){
  float res = 1.0, t = mint, ph = 1e10;
  for (int i = 0; i < 40; i++){
    float h = mapAll(ro + rd * t).x;
    float y = h * h / (2.0 * ph);
    float d = sqrt(max(h * h - y * y, 0.0));
    res = min(res, 9.0 * d / max(0.0, t - y));
    ph = h;
    t += clamp(h, 0.02, 0.25);
    if (res < 0.002 || t > maxt) break;
  }
  res = saturate(res);
  return res * res * (3.0 - 2.0 * res);
}

float ambientOcclusion(vec3 p, vec3 n){
  float occ = 0.0, sca = 1.0;
  for (int i = 0; i < 5; i++){
    float h = 0.02 + 0.11 * float(i);
    occ += (h - mapAll(p + h * n).x) * sca;
    sca *= 0.9;
  }
  return saturate(1.0 - 2.2 * occ);
}

vec3 toneMap(vec3 c){
  // Filmic curve keeps clay highlights soft instead of clipping.
  c = max(vec3(0.0), c);
  c = (c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14);
  return pow(saturate3(c), vec3(1.0 / 2.2));
}

void main(){
  vec2 uv = (2.0 * gl_FragCoord.xy - uRes) / uRes.y;
  vec3 ro = uCamPos;
  vec3 ww = normalize(uCamTarget - ro);
  vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
  vec3 vv = cross(uu, ww);
  float fl = 1.0 / tan(radians(uFov) * 0.5);
  vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

  // March the scene.
  float t = 0.0; vec2 hit = vec2(-1.0);
  for (int i = 0; i < 110; i++){
    vec2 h = mapAll(ro + rd * t);
    if (h.x < 0.0006 * t){ hit = vec2(t, h.y); break; }
    t += h.x;
    if (t > 30.0) break;
  }

  vec3 keyDir = normalize(vec3(-0.55, 0.85, 0.65));
  vec3 fillDir = normalize(vec3(0.8, 0.25, 0.4));
  vec3 keyCol = vec3(1.05, 1.0, 0.94);
  vec3 fillCol = vec3(0.55, 0.62, 0.78);

  if (hit.y < 0.0){
    // Background: transparent, except a soft shadow and contact darkening on the floor.
    float tf = (uFloor - ro.y) / rd.y;
    if (tf > 0.0 && rd.y < 0.0){
      vec3 fp = ro + rd * tf;
      float sh = softShadow(fp + vec3(0.0, 0.002, 0.0), keyDir, 0.02, 8.0);
      float ao = ambientOcclusion(fp, vec3(0.0, 1.0, 0.0));
      float fade = exp(-0.12 * dot(fp.xz, fp.xz));
      float a = saturate((1.0 - sh) * 0.32 + (1.0 - ao) * 0.55) * fade;
      vec3 shade = mix(vec3(0.08, 0.09, 0.12), vec3(0.0), uDark);
      fragColor = vec4(shade * a, a);
      return;
    }
    fragColor = vec4(0.0);
    return;
  }

  vec3 p = ro + rd * hit.x;
  vec3 n = calcNormal(p);
  int m = int(hit.y + 0.5);
  vec3 base = uColor[m];
  ${CUSTOM_COLOR}
  float gloss = uGloss[m];
  float glow = uGlow[m];

  float occ = ambientOcclusion(p, n);
  float sh = softShadow(p + n * 0.003, keyDir, 0.02, 8.0);
  float wrap = 0.35;
  float dKey = saturate((dot(n, keyDir) + wrap) / (1.0 + wrap));
  float dFill = saturate((dot(n, fillDir) + wrap) / (1.0 + wrap));
  float sky = 0.5 + 0.5 * n.y;
  vec3 v = -rd;
  vec3 hKey = normalize(keyDir + v);
  float spec = pow(saturate(dot(n, hKey)), mix(12.0, 90.0, gloss)) * mix(0.08, 0.6, gloss) * sh;
  float fres = pow(1.0 - saturate(dot(n, v)), 3.0);
  float sss = pow(saturate(1.0 - dot(n, v)), 2.0) * 0.18;

  vec3 col = vec3(0.0);
  col += base * keyCol * dKey * mix(0.35, 1.0, sh) * 1.05;
  col += base * fillCol * dFill * 0.35 * occ;
  col += base * vec3(0.55, 0.6, 0.7) * sky * 0.42 * occ;
  col += base * sss;
  col += vec3(1.0) * spec;
  col += vec3(0.9, 0.95, 1.0) * fres * 0.18 * occ;
  col = mix(col, base * 1.25, glow);
  fragColor = vec4(toneMap(col), 1.0);
}
```
Vertex shader: `#version 300 es` / `in vec2 aPos; void main(){ gl_Position = vec4(aPos, 0.0, 1.0); }` with the attribute buffer `[-1,-1, 3,-1, -1,3]`.

**Preview:** write a one-page HTML file that creates a WebGL2 canvas (alpha: true, premultipliedAlpha: true) and compiles the shader exactly as above. Paste your scene in, set the uniforms (camera defaults from B1; convert palette hex to linear), and animate `uTime` with `performance.now()/1000 % loop`. Show it at 280x280 on a light and a dark background. Look at several moments of the loop, and iterate until every scene meets B4.

---

## Deliverables
1. Five icon JSON files: `nav.json`, `layout.json`, `trading.json`, `status.json`, `media.json`.
2. Thirty scene files at the paths in B6.
3. A short table: for each scene, the motion you chose and its `still` time.

Before you finish, check that every name and id is spelled exactly as given, that every JSON file parses, and that every scene compiles in the preview.
