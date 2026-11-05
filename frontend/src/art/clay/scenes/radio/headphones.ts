import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** Chunky over-ear clay headphones that turn slowly left and right. */
export const radioHeadphones: ClaySceneDef = {
  id: 'radio-headphones',
  workspace: 'radio',
  title: 'Headphones',
  loop: 6,
  still: 0.6,
  floor: -1.25,
  camera: { position: [0.9, 1.35, 6.5], target: [0, -0.02, 0], fov: 30 },
  materials: [
    { color: CLAY.coral, gloss: 0.4 }, // 0 shells and band
    { color: CLAY.ink, gloss: 0.15 },  // 1 cushions and band pad
    { color: CLAY.cream, gloss: 0.5 }, // 2 outer cap
    { color: CLAY.stone, gloss: 0.6 }, // 3 hinges
  ],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.0, 0.05 * sin(a * 2.0), 0.0);
  q.xz = rot2(0.45 * sin(a)) * q.xz;

  // Headband: a flat rounded strap arcing over the top (xy plane).
  vec3 b = q - vec3(0.0, -0.1, 0.0);
  vec2 prof = vec2(length(b.xy) - 1.05, b.z);
  vec2 pq = abs(prof) - vec2(0.07, 0.17) + 0.06;
  float band = length(max(pq, 0.0)) + min(max(pq.x, pq.y), 0.0) - 0.06;
  band = max(band, -b.y);
  vec2 res = vec2(band, 0.0);

  // Soft pad under the crown of the band.
  vec2 padq = vec2(length(b.xy) - 0.94, b.z);
  float pad = length(padq / vec2(0.07, 0.13)) * 0.07 - 0.07;
  pad = smax(pad, 0.62 - b.y, 0.08);
  res = opU(res, vec2(pad, 1.0));

  // Mirror for the two ear cups.
  vec3 c = vec3(abs(q.x) - 1.08, q.y + 0.58, q.z);

  // Hinge joining band end to cup.
  res = opU(res, vec2(sdCapsule(c, vec3(-0.03, 0.48, 0.0), vec3(0.0, 0.3, 0.0), 0.1), 3.0));

  // Cup shell (axis along x) and a raised outer cap.
  vec3 cx = vec3(c.y * 0.9, c.x, c.z);
  float shell = sdCylinder(cx - vec3(0.0, 0.02, 0.0), 0.46, 0.17, 0.12);
  res = opU(res, vec2(shell, 0.0));
  float cap = sdCylinder(cx - vec3(0.0, 0.2, 0.0), 0.29, 0.05, 0.04);
  res = opU(res, vec2(cap, 2.0));

  // Thick plush cushion on the inner face, with a soft fabric centre.
  vec2 cy = vec2(c.y * 0.9, c.z);
  vec2 cq = vec2(length(cy) - 0.28, c.x + 0.21);
  float cushion = length(cq) - 0.17;
  float fabric = sdCylinder(cx - vec3(0.0, -0.2, 0.0), 0.3, 0.07, 0.05);
  cushion = smin(cushion, fabric, 0.06);
  res = opU(res, vec2(cushion, 1.0));
  return res;
}
`,
};
