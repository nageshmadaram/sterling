import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A little clay broadcast desk: a microphone hangs from a boom arm, three
 * mixer faders glide up and down and the ON AIR lamp breathes red.
 */
export const radioStudio: ClaySceneDef = {
  id: 'radio-studio',
  workspace: 'radio',
  title: 'Studio desk',
  loop: 6,
  still: 0.9,
  floor: -1.1,
  camera: { position: [2.6, 2.3, 6.6], target: [0.05, -0.12, 0], fov: 28 },
  customColor: true,
  materials: [
    { color: CLAY.peach, gloss: 0.2 },             // 0 desk
    { color: CLAY.ink, gloss: 0.3 },               // 1 mixer body, lamp housing
    { color: CLAY.cream, gloss: 0.45 },            // 2 fader caps
    { color: CLAY.slate, gloss: 0.35 },            // 3 boom arm, posts
    { color: CLAY.fog, gloss: 0.5 },               // 4 mic body
    { color: CLAY.stone, gloss: 0.3 },             // 5 mic grille
    { color: CLAY.red, gloss: 0.4, glow: 0.85 },   // 6 ON AIR lamp face
    { color: 'accent', gloss: 0.5 },               // 7 mixer knobs, joint, mic band
  ],
  glsl: `
// Mixer frame: on the desk's right half, top tilted toward the viewer.
vec3 mixerSpace(vec3 p){
  vec3 m = p - vec3(0.42, -0.12, 0.12);
  m.yz = rot2(0.42) * m.yz;
  return m;
}
// Lamp frame: on its post at the back right, turned to face the camera.
vec3 lampSpace(vec3 p){
  vec3 l = p - vec3(0.95, 0.66, -0.42);
  l.xz = rot2(0.35) * l.xz;
  return l;
}

vec2 sceneMap(vec3 p, float t){
  float ph = t * TAU / 6.0;
  // Desk: top slab and two slab legs.
  vec2 res = vec2(sdRoundBox(p - vec3(0.0, -0.26, 0.0), vec3(1.3, 0.07, 0.62), 0.06), 0.0);
  vec3 lg = p - vec3(0.0, -0.68, 0.0); lg.x = abs(lg.x) - 1.08;
  res = opU(res, vec2(sdRoundBox(lg, vec3(0.08, 0.4, 0.52), 0.06), 0.0));

  // Mixer with three faders and two knobs.
  vec3 m = mixerSpace(p);
  res = opU(res, vec2(sdRoundBox(m, vec3(0.5, 0.11, 0.34), 0.08), 1.0));
  float bm = length(m - vec3(0.0, 0.14, 0.0)) - 0.62;
  // Far away (also for shadow and AO probes) the bound stands in for the detail.
  if (bm < 0.45){
    for (int i = 0; i < 3; i++){
      float fi = float(i);
      float z = 0.16 * sin(ph * (fi < 0.5 ? 1.0 : 2.0) + fi * 2.1);
      vec3 c = m - vec3(-0.3 + fi * 0.19, 0.14, z);
      res = opU(res, vec2(sdRoundBox(c, vec3(0.065, 0.045, 0.05), 0.035), 2.0));
    }
    vec3 k = m - vec3(0.3, 0.13, 0.0); k.z = abs(k.z) - 0.13;
    res = opU(res, vec2(sdCylinder(k, 0.075, 0.05, 0.03), 7.0));
  } else res.x = min(res.x, bm);

  // Boom arm from a clamp at the back left, holding the mic upright.
  vec3 a0 = vec3(-1.02, -0.2, -0.4);
  vec3 a1 = vec3(-0.98, 0.72, -0.28);
  vec3 a2 = vec3(-0.62, 0.24, 0.16);
  res = opU(res, vec2(sdCylinder(p - vec3(-1.02, -0.14, -0.4), 0.1, 0.08, 0.04), 3.0));
  res = opU(res, vec2(sdCapsule(p, a0, a1, 0.045), 3.0));
  res = opU(res, vec2(sdCapsule(p, a1, a2, 0.045), 3.0));
  res = opU(res, vec2(sdSphere(p - a1, 0.075), 7.0));

  // Microphone: slim body, accent band and a big pill-shaped grille head.
  vec3 mc = vec3(-0.48, 0.0, 0.22);
  float bmic = length(p - mc - vec3(0.0, 0.32, 0.0)) - 0.5;
  if (bmic < 0.45){
    res = opU(res, vec2(sdCapsule(p, mc + vec3(0.0, 0.02, 0.0), mc + vec3(0.0, 0.3, 0.0), 0.105), 4.0));
    res = opU(res, vec2(sdCylinder(p - mc - vec3(0.0, 0.34, 0.0), 0.15, 0.045, 0.03), 7.0));
    res = opU(res, vec2(sdCapsule(p, mc + vec3(0.0, 0.47, 0.0), mc + vec3(0.0, 0.6, 0.0), 0.17), 5.0));
  } else res.x = min(res.x, bmic);

  // ON AIR lamp on a short post at the back right.
  res = opU(res, vec2(sdCapsule(p, vec3(0.95, -0.2, -0.42), vec3(0.95, 0.45, -0.42), 0.04), 3.0));
  vec3 l = lampSpace(p);
  res = opU(res, vec2(sdRoundBox(l, vec3(0.42, 0.19, 0.1), 0.08), 1.0));
  res = opU(res, vec2(sdRoundBox(l - vec3(0.0, 0.0, 0.08), vec3(0.35, 0.13, 0.05), 0.06), 6.0));
  return res;
}

// Distance to a 2D segment, for the lamp's stroke lettering.
float seg2(vec2 p, vec2 a, vec2 b){ vec2 pa = p - a, ba = b - a; float h = saturate(dot(pa, ba) / dot(ba, ba)); return length(pa - ba * h); }

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  float ph = t * TAU / 6.0;
  if (m == 6.0){
    // Soft blink, three times per loop, with "ON AIR" in simple strokes.
    float on = ease(0.5 + 0.7 * cos(ph * 3.0));
    vec2 u = lampSpace(p).xy / 0.11;
    vec2 o = u - vec2(-2.125, 0.0);
    float d = abs(length(o / vec2(0.75, 1.0)) - 0.8) * 0.75;
    vec2 nn = u - vec2(-0.775, 0.0);
    d = min(d, seg2(nn, vec2(-0.4, -0.8), vec2(-0.4, 0.8)));
    d = min(d, seg2(nn, vec2(-0.4, 0.8), vec2(0.4, -0.8)));
    d = min(d, seg2(nn, vec2(0.4, -0.8), vec2(0.4, 0.8)));
    vec2 aa = u - vec2(0.825, 0.0);
    d = min(d, seg2(aa, vec2(-0.45, -0.8), vec2(0.0, 0.8)));
    d = min(d, seg2(aa, vec2(0.0, 0.8), vec2(0.45, -0.8)));
    d = min(d, seg2(aa, vec2(-0.25, -0.15), vec2(0.25, -0.15)));
    d = min(d, seg2(u - vec2(1.625, 0.0), vec2(0.0, -0.8), vec2(0.0, 0.8)));
    vec2 rr = u - vec2(2.325, 0.0);
    d = min(d, seg2(rr, vec2(-0.35, -0.8), vec2(-0.35, 0.8)));
    d = min(d, abs(length((rr - vec2(-0.1, 0.38)) / vec2(1.0, 0.85)) - 0.4));
    d = min(d, seg2(rr, vec2(-0.1, 0.0), vec2(0.4, -0.8)));
    float ink = 1.0 - smoothstep(0.14, 0.24, d);
    vec3 panel = base * mix(0.28, 1.2, on);
    vec3 letters = mix(base * 0.5, vec3(1.0, 0.93, 0.85), on);
    return mix(panel, letters, ink);
  }
  if (m == 1.0){
    // Fader slots printed on the mixer top.
    vec3 q = mixerSpace(p);
    if (q.y > 0.06){
      float slot = 1e3;
      for (int i = 0; i < 3; i++){
        float x = -0.3 + float(i) * 0.19;
        slot = min(slot, max(abs(q.x - x) - 0.018, abs(q.z) - 0.23));
      }
      return mix(base * 0.4, base, smoothstep(0.0, 0.012, slot));
    }
  }
  if (m == 5.0){
    // Mesh grille: crossed diagonal lines.
    vec3 q = p - vec3(-0.48, 0.535, 0.22);
    float a = atan(q.z, q.x) / TAU * 10.0;
    vec2 g = abs(fract(vec2(q.y * 9.4 + a, q.y * 9.4 - a)) - 0.5);
    float line = smoothstep(0.3, 0.45, max(g.x, g.y));
    return mix(base, base * 0.62, line);
  }
  return base;
}
`,
};
