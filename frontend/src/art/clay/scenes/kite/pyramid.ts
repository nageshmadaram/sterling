import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A four-step clay pyramid in graded pastels, an upward arrow bobbing on top. */
export const kitePyramid: ClaySceneDef = {
  id: 'kite-pyramid',
  workspace: 'kite',
  title: 'Growth pyramid',
  loop: 6,
  still: 1.5,
  floor: -1.06,
  camera: { position: [2.1, 2.5, 7.0], target: [0, -0.08, 0], fov: 30 },
  materials: [
    { color: CLAY.lilac, gloss: 0.25 }, // 0 base tier
    { color: CLAY.pink, gloss: 0.25 },  // 1 second tier
    { color: CLAY.peach, gloss: 0.25 }, // 2 third tier
    { color: CLAY.lemon, gloss: 0.25 }, // 3 top tier
    { color: 'up', gloss: 0.5 },        // 4 arrow
  ],
  glsl: `
// Isosceles triangle in 2D: base on y=0 from -w..w, apex at (0,h).
float sdHead2(vec2 p, float w, float h){
  p.x = abs(p.x);
  vec2 a = vec2(w, 0.0), e = vec2(-w, h);
  vec2 pa = p - a;
  vec2 d1 = pa - e * saturate(dot(pa, e) / dot(e, e));
  vec2 d2 = vec2(p.x - min(p.x, w), p.y);
  float d = sqrt(min(dot(d1, d1), dot(d2, d2)));
  bool inside = p.y > 0.0 && (p.x * h + p.y * w) < w * h;
  return inside ? -d : d;
}
float sdBox2(vec2 p, vec2 b){ vec2 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }

// A chunky up-arrow: 2D outline, softened, extruded with rounded edges.
float sdArrow(vec3 p){
  float head = sdHead2(p.xy, 0.34, 0.36);
  float shaft = sdBox2(p.xy - vec2(0.0, -0.18), vec2(0.1, 0.2));
  float d2 = smin(head, shaft, 0.05) - 0.04;
  float e = 0.07;
  vec2 w = vec2(d2 + e, abs(p.z) - 0.12 + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}

vec2 sceneMap(vec3 p, float t){
  float ph = t * TAU / 6.0;
  vec3 q = p;
  q.xz = rot2(0.62) * q.xz;
  // Four stacked pillowy slabs, each narrower than the one below, softly pressed together.
  vec2 res = vec2(1e5, 0.0);
  for (int i = 0; i < 4; i++){
    float fi = float(i);
    float hw = 1.0 - fi * 0.235;
    float y = -0.89 + fi * 0.32;
    float d = sdRoundBox(q - vec3(0.0, y, 0.0), vec3(hw, 0.17, hw), 0.12);
    res = vec2(smin(res.x, d, 0.03), d < res.x ? fi : res.y);
  }
  // Arrow hovers above the top step, bobbing and swaying gently; it faces the viewer.
  const float S = 1.22;
  vec3 a = p - vec3(0.0, 0.94 + 0.11 * sin(ph), 0.0);
  a.xz = rot2(-0.3 + 0.22 * sin(ph + 1.2)) * a.xz;
  float ab = length(a);
  // Bounding sphere: outside it the arrow is at least ab - 0.66 away (kept far enough out
  // that shadow and occlusion probes never see the cheap estimate).
  res = opU(res, vec2(ab < 1.3 ? sdArrow(a / S) * S : ab - 0.66, 4.0));
  return res;
}
`,
};
