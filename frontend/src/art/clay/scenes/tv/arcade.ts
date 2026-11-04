import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** PLACEHOLDER: replace with the finished scene. */
export const tvArcade: ClaySceneDef = {
  id: 'tv-arcade',
  workspace: 'tv',
  title: 'Arcade cabinet',
  materials: [{ color: CLAY.fog }],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  return vec2(sdSphere(p - vec3(0.0, 0.1 * sin(t * TAU / 6.0), 0.0), 0.8), 0.0);
}
`,
};
