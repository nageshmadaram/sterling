import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chunky retro CRT computer whose glowing screen draws a stepped pixel chart. */
export const kitePixel: ClaySceneDef = {
  id: 'kite-pixel',
  workspace: 'kite',
  title: 'Retro chart terminal',
  loop: 6,
  still: 4.5,
  floor: -1.0,
  camera: { position: [2.0, 1.5, 7.6], target: [0.05, 0.0, 0.25], fov: 28 },
  customColor: true,
  materials: [
    { color: CLAY.paper, gloss: 0.2 },             // 0 case
    { color: CLAY.night, gloss: 0.6, glow: 0.92 }, // 1 CRT screen
    { color: CLAY.stone, gloss: 0.2 },             // 2 plinth
    { color: CLAY.ink, gloss: 0.3 },               // 3 floppy slot
    { color: CLAY.mint, gloss: 0.4, glow: 0.7 },   // 4 power LED (also the phosphor colour)
    { color: CLAY.paper, gloss: 0.2 },             // 5 keyboard
    { color: CLAY.fog, gloss: 0.3 },               // 6 key caps
  ],
  glsl: `
const vec2 SCR = vec2(0.72, 0.52);   // screen half-size
const vec3 SCR_C = vec3(0.0, 0.34, 0.72);
const float COLS = 16.0;
const float ROWS = 11.0;

vec3 caseSpace(vec3 p){ vec3 q = p; q.xz = rot2(0.24) * q.xz; return q; }

/** Chart height (row) of column c: a stepped climb with a couple of dips. */
float colHeight(float c){ return clamp(floor(1.6 + 0.5 * c + 1.5 * sin(c * 1.15 + 0.4)), 1.0, ROWS - 2.0); }

vec2 sceneMap(vec3 p, float t){
  vec3 q = caseSpace(p);
  // Case: front block blended into the tapered CRT back, with a bezel recess.
  float body = sdRoundBox(q - vec3(0.0, 0.18, 0.0), vec3(1.0, 0.93, 0.72), 0.2);
  body = smin(body, sdRoundBox(q - vec3(0.0, 0.3, -0.85), vec3(0.72, 0.66, 0.4), 0.28), 0.12);
  float recess = sdPanel(q - vec3(0.0, SCR_C.y, 0.84), SCR + 0.1, 0.2, 0.17);
  vec2 res = vec2(smax(body, -recess, 0.04), 0.0);
  // Bulging glass: a rounded slab capped by a large sphere.
  vec3 s = q - SCR_C;
  float glass = max(sdPanel(s + vec3(0.0, 0.0, 0.1), SCR, 0.1, 0.12), length(s + vec3(0.0, 0.0, 4.0)) - 4.06);
  res = opU(res, vec2(glass, 1.0));
  // Plinth, floppy slot and power LED.
  res = opU(res, vec2(sdRoundBox(q - vec3(0.0, -0.87, -0.05), vec3(0.86, 0.1, 0.62), 0.07), 2.0));
  res = opU(res, vec2(sdRoundBox(q - vec3(0.36, -0.46, 0.72), vec3(0.36, 0.045, 0.04), 0.03), 3.0));
  res = opU(res, vec2(sdSphere(q - vec3(-0.72, -0.46, 0.7), 0.065), 4.0));
  // Keyboard tilted toward the viewer.
  vec3 k = q - vec3(0.0, -0.9, 1.18);
  k.yz = rot2(-0.16) * k.yz;
  res = opU(res, vec2(sdRoundBox(k, vec3(0.86, 0.07, 0.28), 0.06), 5.0));
  // Key caps: one rounded cap repeated over an 11 x 3 grid.
  vec3 kc = k - vec3(0.0, 0.085, 0.0);
  kc.xz -= 0.145 * clamp(floor(kc.xz / 0.145 + 0.5), vec2(-5.0, -1.0), vec2(5.0, 1.0));
  res = opU(res, vec2(sdRoundBox(kc, vec3(0.055, 0.03, 0.05), 0.025), 6.0));
  return res;
}

vec3 screenColor(vec3 q, float t){
  vec2 uv = (q.xy - SCR_C.xy) / (SCR - 0.05);          // -1..1 across the glass
  vec2 g = (uv * 0.5 + 0.5) * vec2(COLS, ROWS);
  vec2 cell = floor(g);
  vec2 f = fract(g) - 0.5;
  float px = 1.0 - smoothstep(0.32, 0.42, max(abs(f.x), abs(f.y)));
  // Grow column by column, hold with a blinking cursor, then fade and restart.
  float shown = floor(saturate(t / 3.9) * COLS + 0.001);
  float fade = 1.0 - ease((t - 5.3) / 0.6);
  float h = colHeight(cell.x);
  float hp = colHeight(cell.x - 1.0);
  float inCol = step(cell.x, shown - 1.0) * step(0.0, cell.x);
  float line = step(min(h, hp), cell.y) * step(cell.y, max(h, hp));
  if (cell.x < 0.5) line = step(abs(cell.y - h), 0.0);
  float fill = step(cell.y, h - 1.0) * step(0.0, cell.y);
  float cursor = step(abs(cell.x - shown), 0.0) * step(abs(cell.y - colHeight(shown - 1.0)), 0.0);
  cursor *= step(0.5, fract(t * 1.6)) + step(t, 3.9);
  float inside = step(abs(uv.x), 1.0) * step(abs(uv.y), 1.0);
  vec3 phos = uColor[4];
  vec3 bg = vec3(0.018, 0.05, 0.06);
  float bright = inCol * line + cursor * step(cell.x, COLS - 1.0);
  float dim = inCol * fill * (1.0 - line) * 0.16;
  vec3 col = bg + phos * (0.014 * inside * px);             // faint pixel grid
  col = mix(col, phos, dim * inside * px * fade);
  col = mix(col, mix(phos, vec3(1.0), 0.25) * 1.2, saturate(bright) * inside * px * fade);
  // Scanlines and a soft CRT vignette.
  col *= 0.9 + 0.1 * sin(q.y * 120.0);
  col *= 1.0 - 0.35 * pow(length(uv * vec2(0.8, 0.9)), 3.0);
  return col;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  vec3 q = caseSpace(p);
  if (m == 1.0) return screenColor(q, t);
  return base;
}
`,
};
