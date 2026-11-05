import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A clay flying saucer hovering and tilting, its rim lights chasing round. */
export const tvUfo: ClaySceneDef = {
  id: 'tv-ufo',
  workspace: 'tv',
  title: 'UFO',
  loop: 6,
  still: 0.8,
  floor: -9,
  camera: { position: [1.1, 2.0, 6.0], target: [0, 0.12, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.lilac, gloss: 0.4 },              // 0 hull
    { color: CLAY.fog, gloss: 0.45 },               // 1 rim and dome collar
    { color: CLAY.aqua, gloss: 0.95, glow: 0.08 },  // 2 glass dome
    { color: CLAY.violet, gloss: 0.3 },             // 3 belly
    { color: CLAY.lemon, gloss: 0.5, glow: 0.7 },   // 4 rim lights (chase in sceneColor)
    { color: CLAY.lemon, glow: 0.85 },              // 5 belly lamp
  ],
  glsl: `
// Saucer space: hovering up and down while tilting on a slow wobble.
vec3 ufoSpace(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.0, 0.08 * sin(a) + 0.02, 0.0);
  q.xy = rot2(0.13 * sin(a)) * q.xy;
  q.yz = rot2(0.09 * cos(a)) * q.yz;
  return q;
}
vec2 sceneMap(vec3 p, float t){
  vec3 q = ufoSpace(p, t);
  // Wide hull with a soft rim lip around its edge.
  vec2 res = vec2(sdEllipsoid(q, vec3(1.28, 0.33, 1.28)), 0.0);
  res = opU(res, vec2(sdTorus(q, 1.2, 0.085), 1.0));
  // Belly and a small glowing lamp underneath.
  res = opU(res, vec2(sdEllipsoid(q - vec3(0.0, -0.2, 0.0), vec3(0.62, 0.2, 0.62)), 3.0));
  res = opU(res, vec2(sdEllipsoid(q - vec3(0.0, -0.36, 0.0), vec3(0.26, 0.08, 0.26)), 5.0));
  // Glass dome sitting in a collar.
  res = opU(res, vec2(sdEllipsoid(q - vec3(0.0, 0.22, 0.0), vec3(0.6, 0.6, 0.6)), 2.0));
  res = opU(res, vec2(sdTorus(q - vec3(0.0, 0.25, 0.0), 0.6, 0.065), 1.0));
  // Eight rim lights (polar repeat): one evaluation for the whole ring.
  float sec = TAU / 8.0;
  float ang = atan(q.z, q.x);
  float idx = floor(ang / sec + 0.5);
  float la = ang - idx * sec;
  vec3 lp = vec3(length(q.xz) * cos(la), q.y, length(q.xz) * sin(la));
  res = opU(res, vec2(sdSphere(lp - vec3(0.96, 0.21, 0.0), 0.11), 4.0));
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 4.0){
    // Lights chase round the rim twice per loop: one bright bulb, a fading tail.
    vec3 q = ufoSpace(p, t);
    float sec = TAU / 8.0;
    float idx = floor(atan(q.z, q.x) / sec + 0.5);
    float head = t * TAU / 6.0 * 2.0;
    float k = 0.5 + 0.5 * cos(idx * sec + head);
    k = pow(k, 3.0);
    return mix(vec3(0.36, 0.27, 0.62), vec3(1.55, 0.9, 0.12), k);
  }
  if (m == 2.0){
    // Glass: deeper in the middle, pale toward the silhouette.
    float f = pow(1.0 - saturate(dot(n, normalize(uCamPos - p))), 2.0);
    return mix(base * 0.8, vec3(0.88, 0.98, 1.0), f * 0.7);
  }
  return base;
}
`,
};
