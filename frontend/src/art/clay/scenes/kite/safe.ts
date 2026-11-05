import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A chunky clay vault: a big combination dial turns back and forth beside a
 * gold handle, on a door hung from two small hinges.
 */
export const kiteSafe: ClaySceneDef = {
  id: 'kite-safe',
  workspace: 'kite',
  title: 'Vault',
  loop: 6,
  still: 1.5,
  floor: -1.12,
  camera: { position: [1.8, 1.5, 5.6], target: [0.03, -0.06, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.teal, gloss: 0.3 },   // 0 safe body
    { color: CLAY.teal, gloss: 0.35 },  // 1 door panel
    { color: CLAY.cream, gloss: 0.3 },  // 2 dial face
    { color: CLAY.gold, gloss: 0.65 },  // 3 dial knob, handle, hinges
    { color: CLAY.ink, gloss: 0.2 },    // 4 feet
    { color: 'accent', gloss: 0.5 },    // 5 index marker
  ],
  glsl: `
float dialAngle(float t){
  float a = TAU * t / 6.0;
  return 1.25 * sin(a) + 0.2 * sin(2.0 * a);
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = p;
  q.xz = rot2(-0.2) * q.xz;
  // Body, raised door and four stubby feet.
  vec2 res = vec2(sdRoundBox(q, vec3(0.98, 0.98, 0.72), 0.24), 0.0);
  res = opU(res, vec2(sdRoundBox(q - vec3(0.0, 0.0, 0.72), vec3(0.8, 0.8, 0.07), 0.12), 1.0));
  float feet = sdRoundBox(vec3(abs(q.x) - 0.66, q.y + 1.04, abs(q.z) - 0.42), vec3(0.15, 0.09, 0.15), 0.06);
  res = opU(res, vec2(feet, 4.0));
  // Two small hinges on the door's left edge.
  vec3 hq = vec3(q.x + 0.86, abs(q.y) - 0.5, q.z - 0.74);
  res = opU(res, vec2(sdCylinder(hq, 0.075, 0.15, 0.04), 3.0));

  // Combination dial: a cream face in a gold bezel and a ridged knob that turns.
  vec3 d = q - vec3(-0.12, 0.05, 0.79);
  vec3 dz = d.xzy;
  float face = sdCylinder(dz - vec3(0.0, 0.04, 0.0), 0.42, 0.05, 0.03);
  float bezel = sdTorus(dz - vec3(0.0, 0.07, 0.0), 0.43, 0.045);
  res = opU(res, vec2(face, 2.0));
  res = opU(res, vec2(bezel, 3.0));
  vec3 k = d;
  k.xy = rot2(dialAngle(t)) * k.xy;
  float knob = sdCylinder(k.xzy - vec3(0.0, 0.15, 0.0), 0.18, 0.08, 0.05);
  float ridge = sdRoundBox(k - vec3(0.0, 0.0, 0.26), vec3(0.055, 0.2, 0.07), 0.045);
  res = opU(res, vec2(smin(knob, ridge, 0.04), 3.0));
  // Index marker above the dial.
  res = opU(res, vec2(sdSphere(q - vec3(-0.12, 0.6, 0.8), 0.05), 5.0));

  // Lever handle on two standoffs.
  vec3 h = q - vec3(0.55, 0.05, 0.79);
  float grip = sdCapsule(h, vec3(0.0, -0.3, 0.17), vec3(0.0, 0.3, 0.17), 0.065);
  float posts = sdCapsule(vec3(h.x, abs(h.y) - 0.24, h.z), vec3(0.0), vec3(0.0, 0.0, 0.17), 0.05);
  res = opU(res, vec2(smin(grip, posts, 0.04), 3.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  vec3 q = p;
  q.xz = rot2(-0.2) * q.xz;
  if (m == 2.0){
    // Dial face: twenty ticks, every fifth longer, turning with the knob.
    vec2 d = q.xy - vec2(-0.12, 0.05);
    d = rot2(dialAngle(t)) * d;
    float r = length(d);
    float ang = atan(d.y, d.x) / TAU * 20.0;
    float f = abs(fract(ang) - 0.5);
    float major = abs(mod(floor(ang + 0.5), 5.0)) < 0.5 ? 1.0 : 0.0;
    float inner = mix(0.31, 0.25, major);
    float tick = smoothstep(0.14, 0.06, (0.5 - f) * r * 6.0) * step(inner, r) * step(r, 0.38);
    // The zero tick (pointing up at rest) is printed in red.
    float zero = abs(floor(ang + 0.5) - 5.0) < 0.5 ? 1.0 : 0.0;
    vec3 ink = mix(vec3(0.2, 0.23, 0.29), vec3(0.89, 0.34, 0.3), zero);
    return mix(base, ink, tick);
  }
  if (m == 1.0){
    // Door: a touch lighter than the body so the panel reads.
    return base * 1.12;
  }
  return base;
}
`,
};
