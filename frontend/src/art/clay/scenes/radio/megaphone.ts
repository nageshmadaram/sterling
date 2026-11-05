import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chunky clay megaphone sending soft sound rings out of its bell. */
export const radioMegaphone: ClaySceneDef = {
  id: 'radio-megaphone',
  workspace: 'radio',
  title: 'Megaphone',
  loop: 4.8,
  still: 1.0,
  floor: -1.2,
  camera: { position: [1.2, 1.4, 7.6], target: [0.05, -0.3, 0], fov: 30 },
  materials: [
    { color: CLAY.cream, gloss: 0.25 },  // 0 barrel
    { color: CLAY.red, gloss: 0.35 },    // 1 bell outside
    { color: CLAY.paper, gloss: 0.1 },   // 2 bell inside
    { color: CLAY.white, gloss: 0.4 },   // 3 bell rim
    { color: CLAY.slate, gloss: 0.3 },   // 4 handle, end cap
    { color: CLAY.sky, gloss: 0.5, glow: 0.3 }, // 5 sound rings
    { color: CLAY.lemon, gloss: 0.45 },  // 6 trigger, band
  ],
  glsl: `
// Frustum along x from x0 (radius r0) to x1 (radius r1): a conservative bound.
float frustumX(vec3 p, float x0, float x1, float r0, float r1){
  float k = (r1 - r0) / (x1 - x0);
  float side = (length(p.yz) - (r0 + (p.x - x0) * k)) / sqrt(1.0 + k * k);
  return smax(side, abs(p.x - 0.5 * (x0 + x1)) - 0.5 * (x1 - x0), 0.05);
}
// Ring around the x axis centred at x = c.
float ringX(vec3 p, float c, float R, float r){ return sdTorus(vec3(p.y, p.x - c, p.z), R, r); }

vec2 sceneMap(vec3 p, float t){
  float ph = t * TAU / 4.8;
  vec3 q = p - vec3(-0.55, 0.1, 0.0);
  // Aim at the viewer's right, tipped up a touch, with a slow nod.
  q.xz = rot2(0.42) * q.xz;
  q.xy = rot2(-0.16 - 0.05 * sin(ph)) * q.xy;

  // Barrel and end cap.
  vec2 res = vec2(sdCylinder(vec3(q.y, q.x + 0.78, q.z), 0.3, 0.42, 0.08), 0.0);
  res = opU(res, vec2(sdCylinder(vec3(q.y, q.x + 1.22, q.z), 0.35, 0.07, 0.06), 4.0));
  res = opU(res, vec2(ringX(q, -0.42, 0.31, 0.055), 6.0));

  // Hollow bell: an outer cone minus a slightly smaller inner one.
  float outer = frustumX(q, -0.45, 0.72, 0.28, 0.82);
  float inner = frustumX(q, -0.25, 0.95, 0.16, 0.8);
  float bell = smax(outer, -inner, 0.03);
  res = opU(res, vec2(bell, -inner > outer ? 2.0 : 1.0));
  // Chunky lip that also covers the bell's cut edge.
  res = opU(res, vec2(ringX(q, 0.7, 0.755, 0.09), 3.0));

  // Pistol grip and trigger under the barrel.
  res = opU(res, vec2(sdCapsule(q, vec3(-0.78, -0.2, 0.0), vec3(-0.92, -0.92, 0.0), 0.13), 4.0));
  res = opU(res, vec2(sdCapsule(q, vec3(-0.56, -0.32, 0.0), vec3(-0.6, -0.52, 0.0), 0.055), 6.0));

  // Two sound rings drift out of the bell, growing and thinning away.
  for (int i = 0; i < 2; i++){
    float s = fract(t / 2.4 + float(i) * 0.5);
    float fade = sin(PI * s);
    float r = 0.055 * fade;
    if (r < 0.012) continue;
    float x = 0.86 + s * 1.15;
    float R = 0.6 + s * 0.32;
    res = opU(res, vec2(ringX(q, x, R, r), 5.0));
  }
  return res;
}
`,
};
