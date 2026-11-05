import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chubby clay handheld console whose glowing screen drifts through colours. */
export const tvConsole: ClaySceneDef = {
  id: 'tv-console',
  workspace: 'tv',
  title: 'Handheld console',
  loop: 6,
  still: 1.0,
  floor: -1.05,
  camera: { position: [1.3, 1.5, 7.2], target: [0, 0.0, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.sky, gloss: 0.35 },              // 0 body
    { color: CLAY.ink, gloss: 0.3 },               // 1 screen bezel
    { color: CLAY.mint, gloss: 0.6, glow: 0.85 },  // 2 screen (colour in sceneColor)
    { color: CLAY.ink, gloss: 0.35 },              // 3 D-pad
    { color: CLAY.coral, gloss: 0.5 },             // 4 button A
    { color: CLAY.lemon, gloss: 0.5 },             // 5 button B
    { color: CLAY.slate, gloss: 0.3 },             // 6 small pills
  ],
  glsl: `
// Console space: facing the camera, tipped back a little, with a gentle sway.
vec3 consoleSpace(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.0, 0.05 * sin(a), 0.0);
  q.xz = rot2(-0.28 + 0.08 * sin(a)) * q.xz;
  q.yz = rot2(-0.16 + 0.04 * cos(a)) * q.yz;
  q.xy = rot2(0.05 * sin(a + 1.0)) * q.xy;
  return q;
}
// Rounded rectangle of half-size s and corner radius r, extruded to half-depth d with edge rounding e.
float sdPill(vec3 p, vec2 s, float r, float d, float e){
  vec2 q = abs(p.xy) - s + r;
  float d2 = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
  vec2 w = vec2(d2 + e, abs(p.z) - d + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}
vec2 sceneMap(vec3 p, float t){
  vec3 q = consoleSpace(p, t);
  // Chubby body.
  vec2 res = vec2(sdPill(q, vec2(1.42, 0.86), 0.55, 0.2, 0.15), 0.0);
  // Screen bezel and the glowing screen.
  res = opU(res, vec2(sdPill(q - vec3(0.0, 0.04, 0.17), vec2(0.62, 0.5), 0.14, 0.06, 0.04), 1.0));
  res = opU(res, vec2(sdPill(q - vec3(0.0, 0.04, 0.215), vec2(0.52, 0.4), 0.08, 0.03, 0.02), 2.0));
  // D-pad: two crossed bars.
  vec3 dp = q - vec3(-1.0, 0.02, 0.2);
  float dpad = min(sdRoundBox(dp, vec3(0.25, 0.08, 0.06), 0.045), sdRoundBox(dp, vec3(0.08, 0.25, 0.06), 0.045));
  res = opU(res, vec2(dpad, 3.0));
  // Two round buttons, set on a diagonal; the cylinders face out of the body.
  vec3 ba = q - vec3(1.12, 0.14, 0.2);
  vec3 bb = q - vec3(0.84, -0.14, 0.2);
  res = opU(res, vec2(sdCylinder(ba.xzy, 0.15, 0.07, 0.05), 4.0));
  res = opU(res, vec2(sdCylinder(bb.xzy, 0.15, 0.07, 0.05), 5.0));
  // Start and select pills under the screen.
  res = opU(res, vec2(sdCapsule(q, vec3(-0.2, -0.64, 0.2), vec3(-0.06, -0.64, 0.2), 0.04), 6.0));
  res = opU(res, vec2(sdCapsule(q, vec3(0.06, -0.64, 0.2), vec3(0.2, -0.64, 0.2), 0.04), 6.0));
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 2.0){
    vec3 q = consoleSpace(p, t);
    vec2 uv = (q.xy - vec2(0.0, 0.04)) / vec2(0.52, 0.4);
    // Drift through mint, sky, lilac and peach, easing between them.
    float ph = t / 6.0 * 4.0;
    float i = floor(ph);
    float f = ease(fract(ph) * 1.6 - 0.3);
    vec3 c0 = vec3(0.16, 0.62, 0.45);
    vec3 c1 = vec3(0.2, 0.45, 0.88);
    vec3 c2 = vec3(0.45, 0.3, 0.82);
    vec3 c3 = vec3(0.92, 0.42, 0.3);
    vec3 a = i < 0.5 ? c0 : i < 1.5 ? c1 : i < 2.5 ? c2 : c3;
    vec3 b = i < 0.5 ? c1 : i < 1.5 ? c2 : i < 2.5 ? c3 : c0;
    vec3 c = mix(a, b, f);
    // A tiny platform game: sky gradient, ground, a ledge, a coin and a hopping hero.
    vec3 col = mix(c * 1.2, c * 0.8, uv.y * 0.5 + 0.5);
    vec3 ink = c * 0.32;
    vec3 lite = vec3(1.0, 0.97, 0.86);
    col = mix(col, ink, step(uv.y, -0.5));
    vec2 ledge = abs(uv - vec2(0.45, -0.02)) - vec2(0.32, 0.12);
    col = mix(col, ink, step(max(ledge.x, ledge.y), 0.0));
    float coin = length((uv - vec2(0.45, 0.42)) * vec2(1.0, 0.75)) - 0.12 - 0.025 * sin(t * TAU / 1.5);
    col = mix(col, vec3(1.0, 0.86, 0.4), smoothstep(0.02, -0.02, coin));
    float hop = abs(sin(t * TAU / 3.0 + 0.8));
    vec2 hb = abs(uv - vec2(-0.4, -0.27 + 0.45 * hop)) - vec2(0.16, 0.21);
    float hero = length(max(hb, 0.0)) + min(max(hb.x, hb.y), 0.0) - 0.05;
    col = mix(col, lite, smoothstep(0.015, -0.015, hero));
    return col;
  }
  return base;
}
`,
};
