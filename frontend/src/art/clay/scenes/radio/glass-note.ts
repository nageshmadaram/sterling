import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** PLACEHOLDER: replace with the finished scene. */
export const radioGlassNote: ClaySceneDef = {
  id: 'radio-glass-note',
  workspace: 'radio',
  title: 'Glass note',
  materials: [{ color: CLAY.fog }],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  return vec2(sdSphere(p - vec3(0.0, 0.1 * sin(t * TAU / 6.0), 0.0), 0.8), 0.0);
}
`,
};
