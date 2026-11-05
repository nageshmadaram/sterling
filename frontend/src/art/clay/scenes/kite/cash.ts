import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A neat stack of rounded banknote slabs held by a paper band, with two gold
 * coins hopping beside it in turn.
 */
export const kiteCash: ClaySceneDef = {
  id: 'kite-cash',
  workspace: 'kite',
  title: 'Cash and coins',
  loop: 6,
  still: 0.6,
  floor: -0.82,
  camera: { position: [1.5, 2.0, 6.2], target: [0.2, -0.22, 0.2], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.mint, gloss: 0.2 },   // 0 banknote slabs
    { color: CLAY.cream, gloss: 0.25 }, // 1 paper band
    { color: CLAY.gold, gloss: 0.65 },  // 2 coins
  ],
  glsl: `
// Hop height (0..1) for a coin: a quick arc, then a rest on the floor.
float hop(float t, float offset){
  float ph = fract(t / 3.0 + offset);
  float air = saturate(ph / 0.45);
  return sin(PI * air) * step(ph, 0.45);
}

// Upright coin, face towards +z in its own frame: rim, recessed field, raised centre.
float coin(vec3 c){
  vec3 cz = c.xzy;
  float d = sdCylinder(cz, 0.41, 0.08, 0.04);
  float field = sdCylinder(vec3(cz.x, abs(cz.y) - 0.09, cz.z), 0.31, 0.03, 0.012);
  d = smax(d, -field, 0.012);
  float boss = sdCylinder(cz, 0.16, 0.075, 0.03);
  return smin(d, boss, 0.012);
}

vec2 sceneMap(vec3 p, float t){
  // Stack of six slabs, slightly shuffled for a hand-made look.
  vec3 q = p - vec3(-0.3, 0.0, -0.15);
  q.xz = rot2(0.55) * q.xz;
  vec2 res = vec2(1e5, 0.0);
  for (int i = 0; i < 6; i++){
    float fi = float(i);
    vec3 s = q - vec3(0.035 * sin(fi * 2.3), -0.745 + fi * 0.145, 0.03 * cos(fi * 1.7));
    s.xz = rot2(0.035 * sin(fi * 3.1)) * s.xz;
    res = opU(res, vec2(sdRoundBox(s, vec3(0.8, 0.07, 0.45), 0.06), 0.0));
  }
  // Paper band around the middle of the stack.
  float band = sdRoundBox(q - vec3(0.0, -0.383, 0.0), vec3(0.16, 0.46, 0.505), 0.05);
  res = opU(res, vec2(band, 1.0));

  // Two coins hopping in turn beside the stack.
  float h1 = hop(t, 0.0);
  vec3 c1 = p - vec3(0.72, -0.4 + 0.45 * h1, 0.85);
  c1.xz = rot2(-0.45 + 0.35 * h1) * c1.xz;
  res = opU(res, vec2(coin(c1), 2.0));
  float h2 = hop(t, 0.5);
  vec3 c2 = p - vec3(1.12, -0.4 + 0.45 * h2, 0.05);
  c2.xz = rot2(-0.6 - 0.35 * h2) * c2.xz;
  res = opU(res, vec2(coin(c2), 2.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  vec3 q = p - vec3(-0.3, 0.0, -0.15);
  q.xz = rot2(0.55) * q.xz;
  vec3 qn = n; qn.xz = rot2(0.55) * qn.xz;
  if (m == 0.0){
    if (abs(qn.y) < 0.6){
      // Slab edges: paler paper with fine lines between the notes.
      float layer = smoothstep(0.38, 0.5, abs(fract(q.y * 30.0) - 0.5));
      vec3 edge = mix(base, vec3(0.97, 0.98, 0.94), 0.42);
      return mix(edge, base * 0.82, layer * 0.6);
    }
    // Printed face: a darker inset border and an oval medallion.
    vec2 f = q.xz;
    vec2 e = abs(f) - vec2(0.63, 0.29);
    float border = smoothstep(0.03, 0.0, abs(max(e.x, e.y)));
    float oval = length(f / vec2(0.22, 0.18));
    float medal = smoothstep(1.0, 0.9, oval);
    vec3 col = mix(base, base * vec3(0.62, 0.8, 0.72), border * 0.85);
    col = mix(col, base * vec3(0.78, 0.9, 0.84), medal);
    return col;
  }
  if (m == 1.0){
    // Paper band with two thin gold stripes.
    float lx = abs(q.x);
    float stripe = smoothstep(0.02, 0.0, abs(lx - 0.1));
    return mix(base, vec3(0.91, 0.72, 0.29), stripe);
  }
  return base;
}
`,
};
