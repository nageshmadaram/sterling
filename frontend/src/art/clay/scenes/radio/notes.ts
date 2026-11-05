import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** Two beamed clay eighth notes, bobbing and tipping to the beat. */
export const radioNotes: ClaySceneDef = {
  id: 'radio-notes',
  workspace: 'radio',
  title: 'Music note',
  loop: 6,
  still: 0.8,
  floor: -1.08,
  camera: { position: [1.3, 0.9, 5.4], target: [-0.04, 0.1, 0], fov: 30 },
  materials: [
    { color: CLAY.violet, gloss: 0.5 }, // 0 notes
  ],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  float w = t * TAU / 6.0;
  vec3 q = p - vec3(0.0, 0.1 * sin(w), 0.0);
  q.xy = rot2(0.13 * cos(w)) * q.xy;
  q.xz = rot2(-0.3 + 0.16 * sin(w)) * q.xz;
  // Heads: tilted, slightly flattened ellipsoids.
  vec3 h1 = q - vec3(-0.6, -0.62, 0.0); h1.xy = rot2(0.38) * h1.xy;
  vec3 h2 = q - vec3(0.52, -0.38, 0.0); h2.xy = rot2(0.38) * h2.xy;
  float d = sdEllipsoid(h1, vec3(0.34, 0.25, 0.22));
  d = min(d, sdEllipsoid(h2, vec3(0.34, 0.25, 0.22)));
  // Stems rise from the right of each head into the beam.
  float stems = sdCapsule(q, vec3(-0.33, -0.56, 0.0), vec3(-0.33, 0.8, 0.0), 0.082);
  stems = min(stems, sdCapsule(q, vec3(0.79, -0.32, 0.0), vec3(0.79, 1.0, 0.0), 0.082));
  d = smin(d, stems, 0.07);
  // Beam, sloping up to the right.
  vec3 b = q - vec3(0.23, 0.92, 0.0); b.xy = rot2(0.19) * b.xy;
  d = smin(d, sdRoundBox(b, vec3(0.66, 0.12, 0.12), 0.08), 0.07);
  return vec2(d, 0.0);
}
`,
};
