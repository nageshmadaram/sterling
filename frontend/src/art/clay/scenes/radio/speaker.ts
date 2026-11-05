import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A soft fabric-wrapped clay smart speaker whose light ring breathes. */
export const radioSpeaker: ClaySceneDef = {
  id: 'radio-speaker',
  workspace: 'radio',
  title: 'Smart speaker',
  loop: 6,
  still: 3.0,
  floor: -0.96,
  camera: { position: [1.6, 2.8, 6.6], target: [0.0, -0.1, 0], fov: 27.5 },
  customColor: true,
  materials: [
    { color: CLAY.lilac, gloss: 0.1 },  // 0 fabric body
    { color: CLAY.aqua, gloss: 0.6, glow: 0.85 }, // 1 light ring
    { color: CLAY.slate, gloss: 0.35 }, // 2 foot
    { color: CLAY.cream, gloss: 0.4 },  // 3 top buttons
  ],
  glsl: `
float speakerBreath(float t){ return 0.5 - 0.5 * cos(t * TAU / 6.0); }
vec2 sceneMap(vec3 p, float t){
  float br = speakerBreath(t);
  // Fabric body.
  vec2 res = vec2(sdCylinder(p, 0.86, 0.84, 0.34), 0.0);
  // Foot.
  res = opU(res, vec2(sdCylinder(p - vec3(0.0, -0.86, 0.0), 0.7, 0.07, 0.04), 2.0));
  // Light ring set into the top, swelling as it breathes.
  res = opU(res, vec2(sdTorus(p - vec3(0.0, 0.84, 0.0), 0.4, 0.05 + 0.03 * br), 1.0));
  // Two small buttons in the middle of the top.
  vec3 b = vec3(abs(p.x) - 0.12, p.y - 0.84, p.z);
  res = opU(res, vec2(sdCylinder(b, 0.07, 0.03, 0.025), 3.0));
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 0.0){
    // Woven fabric: offset rows of tiny pressed dots, on the sides and the top.
    vec2 uv = abs(n.y) > 0.75 ? p.xz : vec2(atan(p.z, p.x) * 0.8, p.y);
    uv /= 0.075;
    float row = floor(uv.y);
    uv.x += 0.5 * mod(row, 2.0);
    float dotd = length(fract(uv) - 0.5);
    float dots = 1.0 - smoothstep(0.18, 0.3, dotd);
    return mix(base, base * 0.72, dots);
  }
  if (m == 1.0){
    return base * (0.75 + 0.5 * speakerBreath(t));
  }
  return base;
}
`,
};
