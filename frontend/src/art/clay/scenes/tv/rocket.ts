import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chubby clay rocket bobbing on a flickering flame, with stars twinkling around it. */
export const tvRocket: ClaySceneDef = {
  id: 'tv-rocket',
  workspace: 'tv',
  title: 'Rocket',
  loop: 6,
  still: 1.5,
  floor: -4.5,
  camera: { position: [1.4, 0.9, 7.2], target: [0, 0, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.cream, gloss: 0.3 },              // 0 body
    { color: CLAY.coral, gloss: 0.35 },             // 1 nose and fins
    { color: CLAY.slate, gloss: 0.45 },             // 2 window rim
    { color: CLAY.sky, gloss: 0.9, glow: 0.12 },    // 3 window glass
    { color: CLAY.slate, gloss: 0.3 },              // 4 nozzle
    { color: CLAY.orange, glow: 0.9 },              // 5 flame
    { color: CLAY.lemon, gloss: 0.4, glow: 0.65 },  // 6 stars
  ],
  glsl: `
// Rocket space: bobbing, leaning slightly to the right, with a gentle sway.
vec3 rocketSpace(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.22, 0.35 + 0.09 * sin(a), 0.0);
  q.xy = rot2(-0.26 + 0.05 * sin(a + 0.9)) * q.xy;
  return q;
}
float flameLen(float t){
  float a = t * TAU / 6.0;
  return 1.0 + 0.14 * sin(a * 7.0) + 0.07 * sin(a * 13.0 + 1.3);
}
// A four-point sparkle facing the camera, scaled by its twinkle.
float sparkle(vec3 p, vec3 c, float s){
  vec3 d = p - c;
  d.xz = rot2(-0.19) * d.xz;
  float a = sdEllipsoid(d, vec3(0.17, 0.045, 0.045) * s);
  float b = sdEllipsoid(d, vec3(0.045, 0.17, 0.045) * s);
  return smin(a, b, 0.02 * s);
}
vec2 sceneMap(vec3 p, float t){
  vec3 q = rocketSpace(p, t);
  vec2 res = vec2(1e5, 0.0);
  {
    // Chubby body, pinched toward the nose; the nose cap is a separate colour.
    vec3 b = q;
    b.xz *= 1.0 + 0.34 * max(b.y, 0.0);
    float body = sdEllipsoid(b, vec3(0.56, 0.95, 0.56)) * 0.72;
    res = opU(res, vec2(max(body, q.y - 0.42), 0.0));
    res = opU(res, vec2(max(body - 0.018, 0.42 - q.y), 1.0));
    // Round window on the side that faces the camera.
    vec3 w = q;
    w.xz = rot2(-0.22) * w.xz;
    vec3 wd = w - vec3(0.0, 0.1, 0.53);
    res = opU(res, vec2(sdTorus(vec3(wd.x, wd.z, wd.y), 0.2, 0.055), 2.0));
    res = opU(res, vec2(sdEllipsoid(wd + vec3(0.0, 0.0, 0.01), vec3(0.18, 0.18, 0.07)), 3.0));
    // Three swept fins around the base (polar repeat).
    float sec = TAU / 3.0;
    float ang = atan(q.z, q.x) - 0.75;
    ang = mod(ang + sec * 0.5, sec) - sec * 0.5;
    vec3 f = vec3(length(q.xz) * cos(ang), q.y, length(q.xz) * sin(ang));
    f.y += 0.75 * (f.x - 0.55);
    float fin = sdRoundBox(f - vec3(0.6, -0.66, 0.0), vec3(0.27, 0.27, 0.065), 0.065) * 0.55;
    res = opU(res, vec2(fin, 1.0));
    // Engine nozzle, flaring slightly.
    vec3 nz = q - vec3(0.0, -0.98, 0.0);
    float nr = 0.22 + 0.08 * saturate(-nz.y / 0.14 * 0.5 + 0.5);
    res = opU(res, vec2(sdCylinder(nz, nr, 0.12, 0.05) * 0.9, 4.0));
    // Flickering teardrop flame.
    float L = flameLen(t);
    vec3 fl = q - vec3(0.0, -1.1 - 0.3 * L, 0.0);
    fl.xz *= 1.0 + 1.1 * saturate(-fl.y / (0.44 * L) * 0.5 + 0.35);
    res = opU(res, vec2(sdEllipsoid(fl, vec3(0.25, 0.44 * L, 0.25)) * 0.45, 5.0));
  }
  // Three tiny star twinkles on their own phases.
  float a = t * TAU / 6.0;
  res = opU(res, vec2(sparkle(p, vec3(-1.0, 0.95, 0.2), 0.35 + 0.65 * wave(a, 2.0)), 6.0));
  res = opU(res, vec2(sparkle(p, vec3(1.35, 0.3, -0.1), 0.35 + 0.65 * wave(a + 2.1, 2.0)), 6.0));
  res = opU(res, vec2(sparkle(p, vec3(-1.0, -0.95, 0.3), 0.3 + 0.55 * wave(a + 4.2, 2.0)), 6.0));
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 5.0){
    // Hot yellow core near the nozzle, orange toward the tip.
    vec3 q = rocketSpace(p, t);
    float k = saturate((-q.y - 1.1) / (0.8 * flameLen(t)));
    return mix(vec3(1.0, 0.82, 0.32), base, ease(k));
  }
  return base;
}
`,
};
