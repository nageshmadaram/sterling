import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** Seven soft clay capsule bars on a plinth: an equaliser wave rolling left to right. */
export const radioWave: ClaySceneDef = {
  id: 'radio-wave',
  workspace: 'radio',
  title: 'Sound wave',
  loop: 6,
  still: 1.5,
  floor: -0.92,
  camera: { position: [1.5, 1.5, 7.6], target: [0.0, 0.08, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.paper, gloss: 0.2 }, // 0 plinth
    { color: CLAY.aqua, gloss: 0.45 }, // 1 bars (tinted left to right)
  ],
  glsl: `
float waveBar(float i, float t){
  float w = t * TAU / 6.0;
  float env = 1.0 - 0.3 * (i / 3.0) * (i / 3.0);
  return 0.2 + 1.15 * env * (0.5 + 0.5 * sin(w - i * 0.95));
}
vec2 sceneMap(vec3 p, float t){
  vec3 q = p;
  q.xz = rot2(-0.2) * q.xz;
  // Soft plinth.
  vec2 res = vec2(sdRoundBox(q - vec3(0.0, -0.74, 0.0), vec3(1.6, 0.16, 0.46), 0.15), 0.0);
  // Only the nearest bar and its two neighbours can be closest.
  float i0 = clamp(floor(q.x / 0.42 + 0.5), -3.0, 3.0);
  for (int k = -1; k <= 1; k++){
    float fi = clamp(i0 + float(k), -3.0, 3.0);
    float h = waveBar(fi, t);
    vec3 c = q - vec3(fi * 0.42, 0.0, 0.0);
    float d = sdCapsule(c, vec3(0.0, -0.44, 0.0), vec3(0.0, -0.44 + h, 0.0), 0.15);
    res = opU(res, vec2(d, 1.0));
  }
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 1.0){
    vec3 q = p; q.xz = rot2(-0.2) * q.xz;
    float x = clamp(q.x / 1.26 * 0.5 + 0.5, 0.0, 1.0);
    vec3 a = vec3(0.30, 0.73, 0.53);  // green
    vec3 b = vec3(0.31, 0.56, 0.91);  // blue
    vec3 c = vec3(0.48, 0.38, 0.82);  // violet
    return x < 0.5 ? mix(a, b, x * 2.0) : mix(b, c, x * 2.0 - 1.0);
  }
  return base;
}
`,
};
