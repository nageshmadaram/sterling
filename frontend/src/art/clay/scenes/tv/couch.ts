import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * Couch and screen: a small sofa, seen from behind, faces a retro TV on splayed
 * legs. The picture pans over rolling hills and its glow flickers like a film.
 */
export const tvCouch: ClaySceneDef = {
  id: 'tv-couch',
  workspace: 'tv',
  title: 'Couch and screen',
  loop: 6,
  still: 1.0,
  floor: -1.0,
  camera: { position: [1.6, 2.3, 6.6], target: [0.0, -0.25, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.coral, gloss: 0.25 },           // 0 sofa body
    { color: CLAY.peach, gloss: 0.2 },            // 1 cushions
    { color: CLAY.slate, gloss: 0.4 },            // 2 legs, feet, antennas
    { color: CLAY.teal, gloss: 0.35 },            // 3 TV cabinet
    { color: CLAY.sky, gloss: 0.6, glow: 0.5 },   // 4 screen (printed film)
    { color: CLAY.cream, gloss: 0.4 },            // 5 knobs, antenna tips
  ],
  glsl: `
/** TV-local space: back right, screen turned toward the sofa and the viewer. */
vec3 tvSpace(vec3 p){
  vec3 q = p - vec3(0.68, -0.06, -0.5);
  q.xz = rot2(0.5) * q.xz;
  return q;
}

/** Sofa-local space (front is +z): front left, facing the TV. */
vec3 sofaSpace(vec3 p){
  vec3 s = p - vec3(-0.55, 0.0, 0.5);
  s.xz = rot2(-2.25) * s.xz;
  return s;
}

vec2 sceneMap(vec3 p, float t){
  // Sofa: base, back, mirrored arms, two seat cushions and four feet.
  vec3 s = sofaSpace(p);
  float body = sdRoundBox(s - vec3(0.0, -0.62, 0.0), vec3(0.62, 0.17, 0.38), 0.1);
  body = smin(body, sdRoundBox(s - vec3(0.0, -0.3, -0.29), vec3(0.62, 0.32, 0.11), 0.1), 0.04);
  vec3 sa = vec3(abs(s.x) - 0.72, s.y + 0.47, s.z);
  body = smin(body, sdRoundBox(sa, vec3(0.13, 0.26, 0.39), 0.12), 0.04);
  vec2 res = vec2(body, 0.0);
  float cush = sdRoundBox(vec3(abs(s.x) - 0.3, s.y + 0.39, s.z - 0.05), vec3(0.28, 0.08, 0.3), 0.08);
  res = opU(res, vec2(cush, 1.0));
  vec3 sf = vec3(abs(s.x) - 0.66, s.y + 0.9, abs(s.z) - 0.28);
  res = opU(res, vec2(sdCylinder(sf, 0.06, 0.11, 0.03), 2.0));

  // Retro TV: chunky cabinet with a recessed screen, knobs, rabbit ears and legs.
  vec3 q = tvSpace(p);
  float box = sdRoundBox(q, vec3(0.62, 0.45, 0.38), 0.16);
  vec3 sc = q - vec3(-0.1, 0.0, 0.38);
  box = smax(box, -sdPanel(sc, vec2(0.44, 0.35), 0.06, 0.13), 0.03);
  res = opU(res, vec2(box, 3.0));
  res = opU(res, vec2(sdPanel(sc + vec3(0.0, 0.0, 0.03), vec2(0.42, 0.33), 0.04, 0.12), 4.0));
  vec3 kn = vec3(q.x - 0.46, abs(q.y - 0.02) - 0.13, q.z - 0.38);
  res = opU(res, vec2(sdSphere(kn, 0.07), 5.0));
  // Rabbit ears sway a touch.
  float sway = 0.08 * sin(t * TAU / 6.0 + 0.6);
  vec3 an = q - vec3(0.0, 0.42, -0.05);
  an.xy = rot2(sway) * an.xy;
  an.x = abs(an.x);
  res = opU(res, vec2(sdCapsule(an, vec3(0.04, 0.0, 0.0), vec3(0.36, 0.5, -0.04), 0.03), 2.0));
  res = opU(res, vec2(sdSphere(an - vec3(0.36, 0.5, -0.04), 0.065), 5.0));
  // Splayed legs (four, mirrored).
  vec3 lg = vec3(abs(q.x), q.y, abs(q.z));
  res = opU(res, vec2(sdCapsule(lg, vec3(0.38, -0.4, 0.2), vec3(0.5, -0.9, 0.28), 0.045), 2.0));
  return res;
}

float hash1(float n){ return fract(sin(n * 12.9898) * 43758.5453); }

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m != 4.0) return base;
  vec3 q = tvSpace(p) - vec3(-0.1, 0.0, 0.38);
  vec2 uv = q.xy;
  float a = t * TAU / 6.0;
  // Evening sky, a low sun and two layers of hills panning past.
  vec3 col = mix(vec3(0.96, 0.48, 0.3), vec3(0.3, 0.32, 0.8), smoothstep(-0.12, 0.3, uv.y));
  float sun = 1.0 - smoothstep(0.085, 0.1, length(uv - vec2(0.12, 0.04)));
  col = mix(col, vec3(1.0, 0.88, 0.45), sun);
  float far = -0.02 + 0.06 * sin(uv.x * 6.0 + a) + 0.03 * sin(uv.x * 11.0 - a * 2.0);
  col = mix(col, vec3(0.32, 0.46, 0.78), step(uv.y, far));
  float near = -0.14 + 0.07 * sin(uv.x * 4.0 - a * 2.0 + 1.0);
  col = mix(col, vec3(0.2, 0.62, 0.45), step(uv.y, near));
  // Projector flicker: gentle, stepped, loops with the scene.
  float k = floor(t * 4.0);
  float f = 0.72 + 0.28 * hash1(k) + 0.04 * sin(a * 7.0);
  vec3 tint = mix(vec3(1.0), vec3(0.9, 0.96, 1.08), hash1(k + 17.0));
  // Soft vignette toward the rounded corners.
  float vig = 1.0 - 0.35 * smoothstep(0.15, 0.55, length(uv * vec2(0.8, 1.1)));
  return col * tint * f * vig;
}
`,
};
