import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A chunky clay satellite: a gold body with two gridded solar wings and a
 * small dish on top, slowly turning and drifting as it floats.
 */
export const tvSatellite: ClaySceneDef = {
  id: 'tv-satellite',
  workspace: 'tv',
  title: 'Satellite',
  loop: 8,
  still: 0.4,
  floor: -1.15,
  camera: { position: [1.4, 1.25, 7.3], target: [0.12, 0.0, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.gold, gloss: 0.55 },  // 0 body
    { color: CLAY.paper, gloss: 0.2 },  // 1 body caps
    { color: CLAY.slate, gloss: 0.35 }, // 2 struts, feed, antenna
    { color: CLAY.blue, gloss: 0.6 },   // 3 solar panels (cell grid)
    { color: CLAY.white, gloss: 0.3 },  // 4 dish
    { color: CLAY.coral, gloss: 0.4, glow: 0.65 }, // 5 beacon light
  ],
  glsl: `
// The craft's own frame: a gentle bob plus a slow turn and roll.
vec3 satFrame(vec3 p, float t){
  float a = t * TAU / 8.0;
  vec3 q = p - vec3(0.0, 0.07 * sin(a), 0.0);
  q.xz = rot2(0.38 * sin(a)) * q.xz;
  q.xy = rot2(0.2 + 0.08 * cos(a)) * q.xy;
  return q;
}

// Rounded bowl: a thin arc of a circle (radius R, centre R above the base),
// cut at height dep, revolved about y. Opening faces +y.
float sdDish(vec3 d, float R, float dep, float th){
  vec2 w = vec2(length(d.xz), d.y);
  vec2 v = w - vec2(0.0, R);
  vec2 rim = vec2(sqrt(R * R - (R - dep) * (R - dep)), dep);
  float side = rim.x * v.y - (rim.y - R) * w.x;
  float arc = side < 0.0 ? abs(length(v) - R) : length(w - rim);
  return arc - th;
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = satFrame(p, t);
  // Body and its pale top and bottom caps.
  vec2 res = vec2(sdRoundBox(q, vec3(0.36, 0.4, 0.34), 0.12), 0.0);
  vec3 c = vec3(q.x, abs(q.y) - 0.36, q.z);
  res = opU(res, vec2(sdRoundBox(c, vec3(0.4, 0.07, 0.38), 0.06), 1.0));
  // Mirrored wings: strut, hinge and panel.
  vec3 w = vec3(abs(q.x), q.y, q.z);
  res = opU(res, vec2(sdCapsule(w, vec3(0.36, 0.0, 0.0), vec3(0.66, 0.0, 0.0), 0.05), 2.0));
  res = opU(res, vec2(sdRoundBox(w - vec3(0.62, 0.0, 0.0), vec3(0.05, 0.13, 0.05), 0.04), 2.0));
  res = opU(res, vec2(sdRoundBox(w - vec3(1.1, 0.0, 0.0), vec3(0.46, 0.33, 0.035), 0.03), 3.0));
  // Dish on a short neck, tipped toward the viewer.
  if (length(q - vec3(0.0, 0.72, 0.1)) - 0.6 < res.x){
    res = opU(res, vec2(sdCapsule(q, vec3(0.0, 0.4, 0.0), vec3(0.0, 0.62, 0.06), 0.06), 2.0));
    vec3 d = q - vec3(0.0, 0.62, 0.06);
    d.yz = rot2(0.75) * d.yz;
    res = opU(res, vec2(sdDish(d, 0.46, 0.13, 0.025), 4.0));
    res = opU(res, vec2(sdCapsule(d, vec3(0.0), vec3(0.0, 0.26, 0.0), 0.018), 2.0));
    res = opU(res, vec2(sdSphere(d - vec3(0.0, 0.27, 0.0), 0.045), 2.0));
  }
  // Little antenna with a beacon under the body.
  res = opU(res, vec2(sdCapsule(q, vec3(0.16, -0.44, 0.1), vec3(0.24, -0.72, 0.14), 0.02), 2.0));
  res = opU(res, vec2(sdSphere(q - vec3(0.245, -0.74, 0.14), 0.055), 5.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 3.0){
    // Solar cells: 4 x 3 grid with a pale frame.
    vec3 q = satFrame(p, t);
    vec2 u = vec2(abs(q.x) - 1.1, q.y);
    vec2 cell = vec2(0.92 / 4.0, 0.66 / 3.0);
    vec2 g = abs(fract((u + vec2(0.46, 0.33)) / cell) - 0.5);
    float line = smoothstep(0.38, 0.45, max(g.x * cell.x / cell.y, g.y));
    float edge = smoothstep(0.405, 0.425, abs(u.x)) + smoothstep(0.27, 0.29, abs(u.y));
    vec3 cellCol = base * vec3(0.78, 0.84, 1.0);
    vec3 lineCol = mix(base, vec3(1.0), 0.55);
    return mix(cellCol, lineCol, saturate(line + edge));
  }
  if (m == 0.0){
    // Foil seams on the gold body.
    vec3 q = satFrame(p, t);
    float s = abs(fract(q.y * 4.0 + 0.5) - 0.5);
    return mix(base * 0.88, base, smoothstep(0.03, 0.07, s));
  }
  return base;
}
`,
};
