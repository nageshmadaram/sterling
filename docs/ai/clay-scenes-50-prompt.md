# Prompt: design 50 new original animated 3D scenes for Sterling

Copy everything below the line into any capable AI. It is self-contained: it needs no knowledge of the Sterling codebase, and it carries the exact rendering engine, the house style, the 31 scenes that already exist, and the delivery format.

---

You are a senior 3D illustrator and real-time graphics programmer. Design and implement **50 new, original, animated 3D illustrations** for an app called **Sterling**. They render live in the browser through a small in-house raymarching engine (GLSL signed-distance functions) with a soft "modelling clay" look. Use your best ideas. Every scene must be unique, recognisable, delightful and useful to the app. Work through all 50, check every one visually, and do not stop early.

## 1. What Sterling is (so your ideas fit)

Sterling has three workspaces plus shared app moments:

- **KITE: an options-trading terminal for Indian markets.** It connects to a broker (Zerodha Kite) and trades NSE/BSE index and stock options (NIFTY, BANKNIFTY, SENSEX, FINNIFTY). It covers:
  - signal scanners (SuperTrend, Gamma, Snapback, EMA trend), watchlists, positions, orders and holdings;
  - the option chain and Greeks, and the PCR (put-call ratio);
  - risk controls: daily loss limit, kill switch, drawdown breaker, stop-losses;
  - backtesting, a data lake of market history, an astrology cycle dock, a replay of past sessions;
  - Telegram alerts and Release notes.
  - The tone is calm, precise and trustworthy: money is involved. Never show gambling, slot machines, fire-in-a-panic, explosions or "to the moon" hype.
- **Echo: an internet radio player** (Indian and world stations, Akashvani, music, talk, podcasts, shortwave, sleep timer, a station queue, browsing by country and language).
- **Space: a TV player** (live channels from around the world, a channel guide, picture-in-picture, subtitles, movie night, kids and sports and news channels).
- **Shared app moments:** loading and syncing, sign-in and security, settings, notifications, a To-do list, search, empty states, success, offline and reconnecting, error, update available, and help.

The scenes are used as **loading screens** (one plays while a workspace or panel loads; users can shuffle or pick a favourite per workspace) and as **empty-state and status illustrations**. So each needs a calm loop and a meaningful still frame.

## 2. Originality rules (non-negotiable)

- Design from the idea only. Do not reproduce, trace, recall or adapt any existing illustration, icon, 3D model, character or logo from any library or brand (Icons8, Blender demo files, Pixar, game assets, etc.).
- No brand logos, mascots or trademarks: no Zerodha, NSE, Telegram, YouTube, Netflix, Spotify, Apple, etc. Generic objects are fine (a phone, a paper plane, a TV).
- No text, letters or numbers modelled as geometry, except simple universal symbols built from primitives (₹ as two bars and a curve, %, a play triangle).
- No real people's likenesses. Characters, if any, are simple original blob-creatures (sphere head, dot eyes).

## 3. The 31 scenes that already exist (do not repeat these subjects)

| id | title |
|---|---|
| `kite-analytics-app` | Analytics app |
| `kite-candles` | Candlestick chart |
| `kite-cash` | Cash and coins |
| `kite-dashboard` | Analytics dashboard |
| `kite-glass-bars` | Glass growth bars |
| `kite-money` | Coins and pie chart |
| `kite-pie-arrow` | Pie chart and arrow |
| `kite-pixel` | Retro chart terminal |
| `kite-pyramid` | Growth pyramid |
| `kite-safe` | Vault |
| `radio-glass-note` | Glass note |
| `radio-guitarist` | Guitarist |
| `radio-headphones` | Headphones |
| `radio-megaphone` | Megaphone |
| `radio-notes` | Music note |
| `radio-player` | Music player |
| `radio-robot` | Speaker buddy |
| `radio-speaker` | Smart speaker |
| `radio-studio` | Studio desk |
| `radio-wave` | Sound wave |
| `tv-arcade` | Arcade cabinet |
| `tv-cinema-snacks` | Cinema snacks |
| `tv-console` | Handheld console |
| `tv-couch` | Couch and screen |
| `tv-joystick` | Joystick |
| `tv-popcorn` | Popcorn and drink |
| `tv-rocket` | Rocket |
| `tv-satellite-dish` | Orbiter |
| `tv-satellite` | Satellite |
| `tv-ticket` | Movie ticket |
| `tv-ufo` | UFO |

## 4. What we need: 50 new scenes

Aim for roughly this mix. These are seeds, not a checklist: replace any seed with a better idea, as long as the counts and the variety hold.

**KITE (18), `workspace: 'kite'`, ids `kite-<slug>`**
- option chain as a ladder of stacked tiles
- Greeks (four small orbiting tokens around a core)
- order ticket sliding into a tray
- order filled (a token clicking into a slot)
- stop-loss shield catching a falling coin
- a risk gauge needle settling into the green
- kill switch (a big safe toggle flipping to off)
- an hourglass at expiry
- a bull and bear balance on a seesaw
- a rupee coin rolling along a trend line
- the market-open bell
- a scanner radar dish sweeping
- a broker connection (two plugs meeting)
- a ledger book with turning pages
- a target or bullseye for profit target hit
- a telescope over a chart (backtest)
- a data lake (a pond with floating data cubes)
- a replay film reel of candles
- an astrology dial with planets on rails

**Echo / radio (10), `workspace: 'radio'`, ids `radio-<slug>`**
- vinyl turntable
- cassette with turning spools
- tuning dial with a sweeping needle
- shortwave antenna mast with ripples
- podcast microphone with a pop filter
- sleep timer (a moon over a little speaker)
- equalizer sliders dancing
- globe with radio waves (stations of the world)
- tea cup with steam that moves to the music
- music box with a turning drum

**Space / TV (10), `workspace: 'tv'`, ids `tv-<slug>`**
- retro TV with rabbit ears and a changing screen
- remote control with a pressed button
- channel guide grid of glowing tiles
- picture-in-picture (two screens, a small one floating)
- clapperboard
- a satellite dish receiving rings
- film projector with a beam
- kids' channel: a toy block tower
- sports: a ball bouncing on a little pitch
- news: a desk with a globe

**Shared (12), `workspace: 'shared'`, ids `shared-<slug>`**
- cloud sync with orbiting arrows
- padlock and key (sign-in)
- settings gears meshing
- notification bell with a ringing ripple
- paper plane delivering (alerts sent)
- empty inbox tray
- success check rising out of a badge
- offline (a plug gently unplugging and reconnecting)
- a magnifier sweeping (search)
- a clipboard with ticking checkboxes (To-do)
- a gift box (new release)
- a lifebuoy (help)

### Uniqueness and variety requirements
- **Silhouette:** every scene has a clearly different silhouette from all 81 others (31 existing + your 50). Check this at 64px.
- **Motion:** spread the primary motions across the set: bob or float, spin, tilt or sway, pulse or breathe, grow or stack, slide, swing (pendulum), orbit, roll, press or click, pour or flow, ripple. No single motion type in more than 10 scenes.
- **Palette:** each workspace has a family feel. KITE: paper, mint, coral, sky, gold, ink. Echo: lilac, violet, peach, pink, aqua. Space: teal, sky, coral, lemon, night. Shared: neutral fog and paper with the theme `accent`.
- **Meaning first:** a user must understand the subject in under a second at 96px.

## 5. The engine (exact) and how a scene is written

Types (the exact TypeScript the app uses):
```ts
/**
 * Sterling Clay: original, in-house 3D illustrations rendered live in the
 * browser by signed-distance raymarching. No image, video or font assets, no
 * third-party art, no licence. Every scene is a few dozen lines of GLSL that
 * this repository owns outright.
 */
export type ClayWorkspace = 'kite' | 'radio' | 'tv' | 'shared';

/**
 * A palette colour: a hex value, or a theme role resolved from the live
 * design tokens so scenes follow the user's theme and accent.
 */
export type ClayColor = string | 'accent' | 'accent-soft' | 'ok' | 'warn' | 'critical' | 'info' | 'up' | 'down';

export interface ClayMaterial {
  color: ClayColor;
  /** 0 = chalky clay, 1 = polished. Default 0.25. */
  gloss?: number;
  /** 0..1 self-lit amount for screens, LEDs and flames. Default 0. */
  glow?: number;
}

export interface ClayCamera {
  /** Eye position. Default [0, 1.2, 6]. */
  position?: [number, number, number];
  /** Look-at point. Default [0, 0.3, 0]. */
  target?: [number, number, number];
  /** Vertical field of view in degrees. Default 30. */
  fov?: number;
}

export interface ClaySceneDef {
  id: string;
  workspace: ClayWorkspace;
  /** Short human title, shown to screen readers and in settings. */
  title: string;
  /**
   * GLSL ES 3.00 that defines exactly:
   *   vec2 sceneMap(vec3 p, float t)   // (signed distance, material index)
   * and may use every helper in the prelude (sdRoundBox, smin, rot2, ...).
   * Material indexes refer to `materials` below (0-based, max 12).
   * Optional: `vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t)`
   * when `customColor` is true, for printed details (grids, labels, stripes).
   */
  glsl: string;
  materials: ClayMaterial[];
  customColor?: boolean;
  camera?: ClayCamera;
  /** World-space y of the invisible floor that catches the soft shadow. Default -1. */
  floor?: number;
  /** Loop length in seconds; the time passed to the scene wraps at this. Default 6. */
  loop?: number;
  /** Time used for the still frame (reduced motion, avatars, previews). Default 0.6. */
  still?: number;
}
```
For the new `'shared'` scenes use `workspace: 'shared'` (already allowed by the type).

**What you write per scene:** one TypeScript file exporting a `ClaySceneDef`. Its `glsl` defines `vec2 sceneMap(vec3 p, float t)`, returning (signed distance, material index as a float). It may also define `vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t)` for printed details (stripes, grids, dots), in which case set `customColor: true`. `t` runs from 0 to `loop` and wraps, so use `t * TAU / loop` inside sin/cos for a seamless loop. Header imports: `import { CLAY } from '../../palette';` and `import type { ClaySceneDef } from '../../types';`

**Helpers available in your GLSL:** `PI, TAU, rot2(a)` (mat2), `saturate, ease, wave(t,speed)`; shapes `sdSphere, sdEllipsoid, sdRoundBox(p,halfSize,r), sdBox, sdCylinder(p,r,halfHeight,edge)` (vertical), `sdCapsule(p,a,b,r), sdTorus(p,R,r)` (xz plane), `sdCone(p,r,h)` (apex up), `sdPanel(p,halfSize2,halfDepth,cornerR)`; operators `smin, smax, opU(vec2,vec2)` (union keeping the material), `opShell`. Lighting, soft shadows, ambient occlusion, the soft floor shadow, tone mapping and the transparent background are provided.

**Palette (`CLAY`):**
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
Theme roles allowed as a colour: `'accent'`, `'accent-soft'`, `'up'`, `'down'`, `'ok'`, `'warn'`, `'critical'`, `'info'`. Use `glow` (0..1) for screens, LEDs and flames, and `gloss` (0..1) for polish.

**Reference scene (match this quality and these conventions):**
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

**Engine shader code.** Each scene's shader is assembled as `PRELUDE + SATURATE3 + sceneGlsl + POSTLUDE`, with `${CUSTOM_COLOR}` replaced by `base = sceneColor(float(m), p, n, base, uTime);` when `customColor` is true, or with nothing otherwise. Uniforms:
- `uRes`, `uTime`, `uCamPos`, `uCamTarget`, `uFov`, `uFloor`;
- `uColor[12]`: linear RGB, meaning sRGB hex converted with the standard curve;
- `uGloss[12]`, `uGlow[12]`;
- `uDark`: 1 on dark backgrounds.

The vertex shader is `#version 300 es`, `in vec2 aPos; void main(){ gl_Position = vec4(aPos,0.0,1.0); }`, drawn over the triangle `[-1,-1, 3,-1, -1,3]`. The context is WebGL2 with alpha and premultiplied alpha.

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

## 6. Quality bar (each scene must pass all of these)
1. Recognisable in under a second at 96px, and appealing at 280px.
2. Soft clay look: everything rounded (edge radius at least 0.04), chunky friendly proportions, one hero object, 5-15 parts.
3. Framing: centred, filling 65-80% of the square, nothing cropped at any moment of the loop, a 3/4 view from slightly above. Set `camera` and `floor` per scene.
4. Motion: one calm primary motion plus at most one secondary, a seamless loop of 4-8 s, nothing frantic or flashing. `still` set to the most readable moment.
5. Looks right on light and dark backgrounds; no black blotches, banding, holes or self-shadow streaks. If a bounding early-out causes shadow artefacts, remove it.
6. Performance: at most about 25 primitive evaluations per `sceneMap` call, loops of at most 6 iterations, early-outs only where they are artefact-free.
7. Original and unique, per sections 2 and 4.

## 7. How to check your work
Build a one-page HTML preview: a WebGL2 canvas that compiles the shader exactly as in section 5, with uniforms set from the scene (camera defaults `[0,1.2,6]` → `[0,0.3,0]`, fov 30, floor -1, palette hex converted to linear). Show each scene at 280px on a light card (#f6f7f9) and a dark card (#16181d), with frames at t = 0, 1/4, 1/2 and 3/4 of the loop, plus a 96px thumbnail. Look at every scene and iterate until it meets section 6. Finally, build one contact sheet of all 50 at 96px and check that every silhouette is distinct.

## 8. Deliverables
1. **50 files** at `src/art/clay/scenes/<workspace>/<slug>.ts`, exporting `const <camelCaseOfId>: ClaySceneDef`. `id` = `<workspace>-<slug>`, lowercase kebab, unique, and not one of the existing ids.
2. **A registry snippet:** the 50 import lines and the 50 array entries to append to `src/art/clay/scenes/index.ts`.
3. **A table** with one row per scene: id, title, intended use (loader, empty state or status, and for which screen), primary motion, secondary motion, `loop`, `still`, palette notes.
4. **A short self-review:** the contact sheet description and any scene you would still improve, with why.

Before finishing, check that every file compiles in your preview, every id is unique, no subject repeats section 3, and the motion and palette spread meets section 4.
