import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A friendly retro clay boombox: twin speaker cones thump to the beat, the antenna sways. */
export const radioPlayer: ClaySceneDef = {
  id: 'radio-player',
  workspace: 'radio',
  title: 'Music player',
  loop: 6,
  still: 0.1,
  floor: -0.74,
  camera: { position: [1.7, 1.5, 7.4], target: [0.12, 0.38, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.coral, gloss: 0.3 },  // 0 body
    { color: CLAY.cream, gloss: 0.35 }, // 1 speaker rims and domes
    { color: CLAY.ink, gloss: 0.15 },   // 2 speaker cones
    { color: CLAY.slate, gloss: 0.4 },  // 3 handle
    { color: CLAY.lemon, gloss: 0.3, glow: 0.35 }, // 4 tuning window
    { color: CLAY.fog, gloss: 0.7 },    // 5 antenna
    { color: CLAY.teal, gloss: 0.45 },  // 6 knob and antenna tip
  ],
  glsl: `
float playerPulse(float t){
  // Three soft thumps per loop.
  float b = 0.5 + 0.5 * cos(t * TAU * 3.0 / 6.0 + 0.5);
  return b * b * b;
}
vec2 sceneMap(vec3 p, float t){
  vec3 q = p;
  q.xz = rot2(-0.18) * q.xz;
  float beat = playerPulse(t);
  // Body.
  vec2 res = vec2(sdRoundBox(q, vec3(1.38, 0.72, 0.4), 0.24), 0.0);
  // Carry handle: one bar on two posts (mirrored).
  vec3 hq = vec3(abs(q.x), q.y, q.z);
  float handle = sdCapsule(hq, vec3(0.0, 1.1, 0.0), vec3(0.62, 1.1, 0.0), 0.085);
  handle = smin(handle, sdCapsule(hq, vec3(0.72, 0.62, 0.0), vec3(0.62, 1.1, 0.0), 0.085), 0.08);
  res = opU(res, vec2(handle, 3.0));
  // Twin speakers (mirrored): rim, cone and dust dome that push out on the beat.
  vec3 s = vec3(abs(q.x) - 0.8, q.y + 0.04, q.z - 0.4);
  float sc = 1.0 + 0.06 * beat;
  res = opU(res, vec2(sdTorus(s.xzy, 0.39 * sc, 0.065), 1.0));
  vec3 c = s - vec3(0.0, 0.0, 0.02 * beat);
  res = opU(res, vec2(sdCylinder(c.xzy, 0.37 * sc, 0.05, 0.04), 2.0));
  res = opU(res, vec2(sdSphere(s - vec3(0.0, 0.0, 0.03 + 0.1 * beat), 0.12 + 0.03 * beat), 1.0));
  // Tuning window and knob between the speakers.
  res = opU(res, vec2(sdPanel(q - vec3(0.0, 0.34, 0.4), vec2(0.27, 0.13), 0.04, 0.06), 4.0));
  vec3 k = q - vec3(0.0, -0.18, 0.42);
  res = opU(res, vec2(sdCylinder(k.xzy, 0.15, 0.07, 0.04), 6.0));
  // Telescopic antenna, swaying gently from a knuckle on the top right.
  vec3 a = q - vec3(1.02, 0.72, -0.12);
  float bound = length(a - vec3(0.3, 0.6, 0.0)) - 0.9;
  if (bound < 0.1){
    float sway = 0.38 + 0.1 * sin(t * TAU / 6.0);
    vec3 dir = vec3(sin(sway), cos(sway), 0.0);
    float ant = sdSphere(a, 0.09);
    ant = min(ant, sdCapsule(a, vec3(0.0), dir * 0.6, 0.05));
    ant = min(ant, sdCapsule(a, dir * 0.6, dir * 1.12, 0.034));
    res = opU(res, vec2(ant, 5.0));
    res = opU(res, vec2(sdSphere(a - dir * 1.14, 0.07), 6.0));
  } else {
    res = opU(res, vec2(bound, 5.0));
  }
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  vec3 q = p; q.xz = rot2(-0.18) * q.xz;
  if (m == 2.0){
    // Pressed rings on the speaker cones.
    float r = length(vec2(abs(q.x) - 0.8, q.y + 0.04));
    float ring = 1.0 - smoothstep(0.05, 0.12, abs(fract(r * 9.0) - 0.5));
    return mix(base, base * 1.7, ring * 0.6);
  }
  if (m == 4.0){
    // Dial ticks and a sweeping red needle.
    float tick = 1.0 - smoothstep(0.06, 0.12, abs(fract(q.x * 14.0) - 0.5) * 2.0 - 0.8);
    tick *= step(0.38, q.y);
    float nx = -0.12 + 0.12 * sin(t * TAU / 6.0);
    float needle = 1.0 - smoothstep(0.012, 0.024, abs(q.x - nx));
    vec3 c = mix(base, base * 0.7, tick * 0.6);
    return mix(c, vec3(0.89, 0.34, 0.3), needle);
  }
  return base;
}
`,
};
