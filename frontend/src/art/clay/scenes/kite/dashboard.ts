import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A tilted clay monitor with three small dashboard cards floating in front of it. */
export const kiteDashboard: ClaySceneDef = {
  id: 'kite-dashboard',
  workspace: 'kite',
  title: 'Analytics dashboard',
  loop: 6,
  still: 0.8,
  floor: -1.05,
  camera: { position: [1.9, 1.3, 7.4], target: [0, -0.04, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.paper, gloss: 0.2 },  // 0 monitor body
    { color: CLAY.fog, gloss: 0.1 },    // 1 screen
    { color: CLAY.stone, gloss: 0.25 }, // 2 stand
    { color: CLAY.white, gloss: 0.3 },  // 3 floating cards
    { color: CLAY.sky, gloss: 0.45 },   // 4 bars
    { color: 'accent', gloss: 0.5 },    // 5 ring gauge
    { color: CLAY.mint, gloss: 0.45 },  // 6 trend line
  ],
  glsl: `
/** Monitor space: turned a little toward the viewer and leaned back. */
vec3 monitorSpace(vec3 p){
  vec3 q = p;
  q.xz = rot2(-0.2) * q.xz;
  q.yz = rot2(0.06) * (q.yz - vec2(-0.9, 0.0)) + vec2(-0.9, 0.0);
  return q;
}

/** Card-local point for card i: each floats on its own phase with a gentle sway. */
vec3 cardSpace(vec3 q, float i, float t){
  vec3 pos = i < 0.5 ? vec3(-1.0, -0.25, 0.55) : (i < 1.5 ? vec3(1.08, 0.78, 0.45) : vec3(0.5, -0.55, 0.8));
  float ph = t * TAU / 6.0 + i * 2.1;
  vec3 c = q - pos - vec3(0.0, 0.1 * sin(ph), 0.0);
  c.xz = rot2(0.12 * (i - 1.0) + 0.06 * sin(ph + 1.0)) * c.xz;
  c.xy = rot2(0.05 * cos(ph)) * c.xy;
  return c;
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = monitorSpace(p);
  // Monitor body, inset screen, neck and foot.
  vec2 res = vec2(sdPanel(q - vec3(0.0, 0.3, 0.0), vec2(1.18, 0.8), 0.09, 0.17), 0.0);
  res = opU(res, vec2(sdPanel(q - vec3(0.0, 0.32, 0.07), vec2(1.04, 0.66), 0.03, 0.1), 1.0));
  res = opU(res, vec2(sdRoundBox(q - vec3(0.0, -0.74, -0.12), vec3(0.15, 0.3, 0.06), 0.05), 2.0));
  res = opU(res, vec2(sdRoundBox(p - vec3(0.06, -0.99, -0.1), vec3(0.58, 0.06, 0.32), 0.06), 2.0));

  // Card 0: mini bar chart (bars bounded by a sphere).
  vec3 c = cardSpace(q, 0.0, t);
  res = opU(res, vec2(sdPanel(c, vec2(0.5, 0.38), 0.05, 0.12), 3.0));
  float b = length(c - vec3(0.0, -0.02, 0.08)) - 0.42;
  if (b < 0.5){
    b = 1e3;
    for (int k = 0; k < 3; k++){
      float id = float(k) - 1.0;
      float hh = 0.09 + 0.065 * (id + 1.0) + 0.018 * sin(t * TAU / 3.0 + id * 1.7);
      b = min(b, sdRoundBox(c - vec3(id * 0.2, -0.24 + hh, 0.08), vec3(0.075, hh, 0.045), 0.045));
    }
  }
  res = opU(res, vec2(b, 4.0));

  // Card 1: ring gauge.
  c = cardSpace(q, 1.0, t);
  res = opU(res, vec2(sdPanel(c, vec2(0.38, 0.38), 0.05, 0.12), 3.0));
  res = opU(res, vec2(sdTorus((c - vec3(0.0, 0.0, 0.08)).xzy, 0.2, 0.06), 5.0));

  // Card 2: trend line (bounded by a sphere).
  c = cardSpace(q, 2.0, t);
  res = opU(res, vec2(sdPanel(c, vec2(0.56, 0.34), 0.05, 0.12), 3.0));
  b = length(c - vec3(0.0, 0.0, 0.08)) - 0.5;
  if (b < 0.5){
    vec3 a0 = vec3(-0.38, -0.16, 0.085), a1 = vec3(-0.14, 0.02, 0.085);
    vec3 a2 = vec3(0.07, -0.07, 0.085), a3 = vec3(0.36, 0.17, 0.085);
    b = min(sdCapsule(c, a0, a1, 0.042), sdCapsule(c, a1, a2, 0.042));
    b = min(b, sdCapsule(c, a2, a3, 0.042));
    b = min(b, sdSphere(c - a3, 0.075));
  }
  res = opU(res, vec2(b, 6.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 1.0){
    // Screen: a printed header strip, side rail and faint grid.
    vec3 q = monitorSpace(p) - vec3(0.0, 0.32, 0.0);
    float head = step(0.48, q.y);
    float rail = step(q.x, -0.72) * (1.0 - head);
    vec2 g = abs(fract(q.xy * 4.0) - 0.5);
    float grid = 1.0 - smoothstep(0.44, 0.48, max(g.x, g.y));
    vec3 col = mix(base * 0.94, base, grid);
    // A faint area chart behind the cards.
    float curve = -0.12 + 0.13 * sin(2.6 * q.x + 0.4) + 0.1 * q.x;
    float area = step(q.y, curve) * step(-0.72, q.x) * (1.0 - head);
    col = mix(col, mix(col, uColor[4], 0.35), area);
    col = mix(col, base * 0.86, max(head, rail));
    return col;
  }
  if (m == 5.0){
    // Gauge: a filled arc (about two thirds) over a pale track.
    vec3 c = cardSpace(monitorSpace(p), 1.0, t);
    float a = atan(c.x, c.y);
    float fill = 1.4 + 0.25 * sin(t * TAU / 6.0);
    return a > -fill * 1.25 && a < fill * 0.85 ? base : vec3(0.87, 0.89, 0.92);
  }
  return base;
}
`,
};
