import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A round clay blob character with dot eyes and rosy cheeks, holding a little
 * guitar: one arm strums across the strings while the head nods to the beat.
 */
export const radioGuitarist: ClaySceneDef = {
  id: 'radio-guitarist',
  workspace: 'radio',
  title: 'Guitarist',
  loop: 6,
  still: 0.5,
  floor: -1.13,
  camera: { position: [1.1, 1.0, 5.9], target: [0.18, -0.08, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.lilac, gloss: 0.3 },  // 0 character
    { color: CLAY.ink, gloss: 0.6 },    // 1 eyes
    { color: CLAY.orange, gloss: 0.45 }, // 2 guitar body
    { color: CLAY.ink, gloss: 0.3 },    // 3 neck and headstock
  ],
  glsl: `
// Character space: a gentle sway towards the camera and a small beat bounce.
vec3 charSpace(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.0, 0.025 * cos(a * 3.0), 0.0);
  q.xz = rot2(-0.32 + 0.08 * sin(a)) * q.xz;
  return q;
}
// Guitar space: neck along +x, face towards +z.
vec3 guitarSpace(vec3 q){
  vec3 g = q - vec3(0.0, -0.5, 0.5);
  g.xy = rot2(0.5) * g.xy;
  return g;
}
// Head space: centred on the head, nodding about the neck.
vec3 headSpace(vec3 q, float t){
  vec3 h = q - vec3(0.0, 0.05, 0.0);
  h.xy = rot2(0.07 * sin(t * TAU / 2.0 + 0.8)) * h.xy;
  return h - vec3(0.0, 0.45, 0.0);
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = charSpace(p, t);

  // Round head on a soft capsule body, two little feet.
  vec3 h = headSpace(q, t);
  float blob = smin(sdSphere(h, 0.52), sdCapsule(q, vec3(0.0, -0.62, 0.0), vec3(0.0, -0.18, 0.0), 0.47), 0.15);
  vec3 f = q; f.x = abs(f.x);
  blob = smin(blob, sdEllipsoid(f - vec3(0.24, -1.02, 0.12), vec3(0.17, 0.11, 0.21)), 0.05);

  // One hand sweeps across the strings by the sound hole; the other holds the neck.
  float strum = sin(t * TAU / 2.0);
  vec3 hand = vec3(vec2(0.0, -0.5) + 0.08 * vec2(0.878, 0.479) + 0.15 * strum * vec2(-0.479, 0.878), 0.68);
  blob = min(blob, sdCapsule(q, vec3(-0.36, -0.22, 0.18), hand, 0.09));
  blob = min(blob, sdCapsule(q, vec3(0.36, -0.2, 0.18), vec3(0.62, -0.16, 0.6), 0.09));
  vec2 res = vec2(blob, 0.0);

  // Dot eyes.
  vec3 e = h; e.x = abs(e.x);
  res = opU(res, vec2(sdEllipsoid(e - vec3(0.17, 0.07, 0.47), vec3(0.055, 0.075, 0.045)), 1.0));

  // The little guitar: two bouts, neck and headstock.
  vec3 g = guitarSpace(q);
  float lower = sdCylinder(vec3(g.x + 0.12, g.z, g.y), 0.34, 0.09, 0.06);
  float upper = sdCylinder(vec3(g.x - 0.24, g.z, g.y), 0.26, 0.09, 0.06);
  res = opU(res, vec2(smin(lower, upper, 0.12), 2.0));
  float neck = sdRoundBox(g - vec3(0.66, 0.0, 0.0), vec3(0.3, 0.065, 0.045), 0.035);
  float head = sdRoundBox(g - vec3(1.04, 0.0, 0.0), vec3(0.11, 0.09, 0.05), 0.045);
  res = opU(res, vec2(min(neck, head), 3.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  vec3 q = charSpace(p, t);
  if (m < 0.5){
    // Rosy cheeks under the eyes.
    vec3 hs = headSpace(q, t);
    vec3 h = vec3(abs(hs.x), hs.yz);
    float ck = smoothstep(0.085, 0.06, length(h - vec3(0.29, -0.06, 0.42)));
    // A small smile between the cheeks.
    float sm = smoothstep(0.016, 0.008, abs(length(hs.xy - vec2(0.0, -0.02)) - 0.075)) * step(hs.y, -0.05) * step(0.3, hs.z);
    vec3 col = mix(base, vec3(0.96, 0.52, 0.62), ck * 0.8);
    return mix(col, vec3(0.2, 0.19, 0.26), sm);
  }
  if (m > 1.5){
    vec3 g = guitarSpace(q);
    float front = step(0.04, g.z);
    vec3 col = base;
    if (m < 2.5){
      // Sound hole and bridge on the face.
      float hole = smoothstep(0.105, 0.095, length(g.xy - vec2(0.2, 0.0)));
      float ring = smoothstep(0.012, 0.004, abs(length(g.xy - vec2(0.2, 0.0)) - 0.13));
      float bridge = step(abs(g.x + 0.26), 0.035) * step(abs(g.y), 0.13);
      col = mix(col, vec3(0.05, 0.05, 0.07), max(hole, bridge) * front);
      col = mix(col, vec3(1.0, 0.92, 0.8), ring * front * 0.8);
    }
    // Three strings from bridge to headstock.
    float sy = abs(abs(g.y) - 0.035);
    float str = min(sy, abs(g.y)) < 0.008 ? 1.0 : 0.0;
    str *= step(-0.26, g.x) * step(g.x, 0.96) * front;
    col = mix(col, vec3(0.95, 0.93, 0.88), str);
    return col;
  }
  return base;
}
`,
};
