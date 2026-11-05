import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A clay smartphone showing chart cards; a small card lifts up and out of the screen. */
export const kiteAnalyticsApp: ClaySceneDef = {
  id: 'kite-analytics-app',
  workspace: 'kite',
  title: 'Analytics app',
  loop: 6,
  still: 2.0,
  floor: -1.25,
  camera: { position: [1.35, 1.2, 6.3], target: [0.0, 0.0, 0], fov: 30 },
  materials: [
    { color: CLAY.violet, gloss: 0.3 },           // 0 phone body
    { color: CLAY.sky, gloss: 0.4, glow: 0.35 },  // 1 screen
    { color: CLAY.white, gloss: 0.2 },            // 2 cards
    { color: CLAY.blue, gloss: 0.4 },             // 3 bars
    { color: 'up', gloss: 0.5 },                  // 4 trend line
    { color: CLAY.coral, gloss: 0.4 },            // 5 donut on the lifted card
    { color: CLAY.fog, gloss: 0.2 },              // 6 text lines
    { color: CLAY.ink, gloss: 0.5 },              // 7 speaker slit
  ],
  glsl: `
float sdRRect(vec2 p, vec2 b, float r){ vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }
// Rounded rectangle (corner radius r) extruded along z by half-depth d, edges rounded by e.
float slab(vec3 p, vec2 b, float r, float d, float e){
  vec2 w = vec2(sdRRect(p.xy, b, r) + e, abs(p.z) - d + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}

vec2 sceneMap(vec3 p, float t){
  float ph = t * TAU / 6.0;
  float s = ease(wave(ph, 1.0));
  // Phone stands turned a little to the left and leaning back.
  vec3 q = p;
  q.xz = rot2(0.42) * q.xz;
  q.yz = rot2(-0.08) * q.yz;
  vec2 res = vec2(slab(q, vec2(0.66, 1.2), 0.26, 0.1, 0.07), 0.0);
  res = opU(res, vec2(slab(q - vec3(0.0, -0.05, 0.09), vec2(0.56, 1.03), 0.18, 0.02, 0.015), 1.0));
  res = opU(res, vec2(sdCapsule(q, vec3(-0.1, 1.09, 0.1), vec3(0.1, 1.09, 0.1), 0.025), 7.0));

  // Cards printed on the screen: a bar chart and a trend line.
  vec3 c = q - vec3(0.0, 0.0, 0.11);
  float cb = length(c - vec3(0.0, 0.35, 0.0));
  if (cb < 1.25){
    res = opU(res, vec2(slab(c - vec3(0.0, 0.58, 0.0), vec2(0.46, 0.3), 0.1, 0.03, 0.02), 2.0));
    for (int i = 0; i < 4; i++){
      float fi = float(i);
      float hgt = 0.08 + 0.05 * fi + 0.025 * sin(ph * 2.0 + fi * 1.4);
      vec3 b = c - vec3(-0.27 + fi * 0.18, 0.38 + hgt, 0.05);
      res = opU(res, vec2(sdRoundBox(b, vec3(0.055, hgt, 0.03), 0.03), 3.0));
    }
    res = opU(res, vec2(slab(c - vec3(0.0, 0.02, 0.0), vec2(0.46, 0.2), 0.1, 0.03, 0.02), 2.0));
    vec3 l = c - vec3(0.0, 0.0, 0.05);
    float line = sdCapsule(l, vec3(-0.32, -0.08, 0.0), vec3(-0.1, 0.03, 0.0), 0.035);
    line = min(line, sdCapsule(l, vec3(-0.1, 0.03, 0.0), vec3(0.08, -0.03, 0.0), 0.035));
    line = min(line, sdCapsule(l, vec3(0.08, -0.03, 0.0), vec3(0.32, 0.1, 0.0), 0.035));
    res = opU(res, vec2(line, 4.0));
  } else {
    res = opU(res, vec2(cb - 0.75, 2.0));
  }

  // The lifted card: rests in the lower slot, then slides up and out toward the viewer.
  vec3 k = c - vec3(0.0, -0.6, 0.0) - vec3(0.28, 0.5, 0.55) * s;
  k.xz = rot2(-0.25 * s) * k.xz;
  k.yz = rot2(0.12 * s) * k.yz;
  float kb = length(k);
  if (kb < 1.05){
    res = opU(res, vec2(slab(k, vec2(0.42, 0.24), 0.1, 0.035, 0.025), 2.0));
    vec3 dn = k - vec3(-0.22, 0.0, 0.04);
    res = opU(res, vec2(sdTorus(dn.xzy, 0.1, 0.04), 5.0));
    res = opU(res, vec2(sdCapsule(k, vec3(-0.02, 0.06, 0.04), vec3(0.26, 0.06, 0.04), 0.03), 6.0));
    res = opU(res, vec2(sdCapsule(k, vec3(-0.02, -0.06, 0.04), vec3(0.16, -0.06, 0.04), 0.03), 6.0));
  } else {
    res = opU(res, vec2(kb - 0.55, 2.0));
  }
  return res;
}
`,
};
