import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chunky clay arcade joystick: the ball-top stick circles round and a button presses down. */
export const tvJoystick: ClaySceneDef = {
  id: 'tv-joystick',
  workspace: 'tv',
  title: 'Joystick',
  loop: 6,
  still: 0.9,
  floor: -0.82,
  camera: { position: [1.5, 1.9, 6.4], target: [0, 0.12, 0], fov: 30 },
  materials: [
    { color: CLAY.mint, gloss: 0.3 },   // 0 base
    { color: CLAY.ink, gloss: 0.35 },   // 1 rubber boot and button ring
    { color: CLAY.fog, gloss: 0.55 },   // 2 stick shaft
    { color: CLAY.red, gloss: 0.6 },    // 3 ball top
    { color: CLAY.lemon, gloss: 0.5 },  // 4 button
  ],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p;
  q.xz = rot2(-0.25) * q.xz;
  // Chunky rounded base.
  vec2 res = vec2(sdRoundBox(q - vec3(0.0, -0.55, 0.0), vec3(1.2, 0.27, 0.8), 0.25), 0.0);
  // Stick: pivots in a rubber boot and circles round once per loop.
  vec3 pivot = vec3(-0.38, -0.25, 0.0);
  float tilt = 0.3;
  vec3 dir = vec3(sin(tilt) * cos(a), cos(tilt), sin(tilt) * sin(a));
  res = opU(res, vec2(sdEllipsoid(q - pivot, vec3(0.36, 0.14, 0.36)), 1.0));
  res = opU(res, vec2(sdCapsule(q, pivot, pivot + dir * 0.9, 0.085), 2.0));
  res = opU(res, vec2(sdSphere(q - pivot - dir * 1.02, 0.3), 3.0));
  // One fat button that presses down twice per loop, in a dark ring.
  float press = ease(smoothstep(0.35, 0.9, sin(a * 2.0 + 0.6)));
  vec3 bp = q - vec3(0.6, -0.24, 0.1);
  res = opU(res, vec2(sdCylinder(bp, 0.27, 0.05, 0.04), 1.0));
  res = opU(res, vec2(sdCylinder(bp - vec3(0.0, 0.1 - 0.08 * press, 0.0), 0.2, 0.1, 0.07), 4.0));
  return res;
}
`,
};
