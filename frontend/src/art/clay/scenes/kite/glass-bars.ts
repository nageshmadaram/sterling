import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * Four pale glass bars on a soft base plate grow one after another, then
 * settle back together; a small arrow rides above the tallest bar.
 */
export const kiteGlassBars: ClaySceneDef = {
  id: 'kite-glass-bars',
  workspace: 'kite',
  title: 'Glass growth bars',
  loop: 6,
  still: 4.2,
  floor: -1.05,
  camera: { position: [1.5, 1.45, 7.3], target: [0.1, 0.16, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.paper, gloss: 0.25 },   // 0 base plate
    { color: '#d9ecf9', gloss: 0.95 },    // 1 glass bar, sky tint
    { color: '#d8f1e6', gloss: 0.95 },    // 2 glass bar, mint tint
    { color: '#e4ddf9', gloss: 0.95 },    // 3 glass bar, lilac tint
    { color: '#d4efef', gloss: 0.95 },    // 4 glass bar, aqua tint
    { color: 'up', gloss: 0.55 },         // 5 arrow
  ],
  glsl: `
// Growth (0..1) of bar i at time t: rise one after another, hold, settle together.
float barGrow(float i, float t){
  float s = mod(t, 6.0) / 6.0;
  float rise = ease((s - 0.06 - 0.11 * i) / 0.2);
  float fall = ease((s - 0.8) / 0.17);
  return rise * (1.0 - fall);
}
float barHeight(float i, float t){
  float rest = 0.3 + 0.14 * i;
  float full = 0.62 + 0.34 * i;
  return mix(rest, full, barGrow(i, t));
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = p;
  q.xz = rot2(-0.2) * q.xz;
  // Base plate.
  vec2 res = vec2(sdRoundBox(q - vec3(0.0, -0.95, 0.0), vec3(1.42, 0.1, 0.5), 0.09), 0.0);
  // Four rounded glass bars standing on the plate.
  float top3 = 0.0;
  for (int i = 0; i < 4; i++){
    float fi = float(i);
    float h = barHeight(fi, t);
    vec3 c = q - vec3(-0.93 + fi * 0.62, -0.86 + 0.5 * h, 0.0);
    res = opU(res, vec2(sdRoundBox(c, vec3(0.22, 0.5 * h, 0.22), 0.12), 1.0 + fi));
    top3 = -0.86 + h;
  }
  // Upward arrow riding just above the tallest bar, with a gentle bob.
  vec3 a = q - vec3(0.93, top3 + 0.16 + 0.05 * sin(t * TAU / 3.0), 0.0);
  float shaft = sdCylinder(a - vec3(0.0, 0.12, 0.0), 0.085, 0.14, 0.06);
  float head = sdCone(a - vec3(0.0, 0.56, 0.0), 0.19, 0.3) - 0.04;
  res = opU(res, vec2(smin(shaft, head, 0.04), 5.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m >= 0.5 && m <= 4.5){
    vec3 q = p; q.xz = rot2(-0.2) * q.xz;
    vec3 qn = n; qn.xz = rot2(-0.2) * qn.xz;
    float fi = m - 1.0;
    float lx = q.x - (-0.93 + fi * 0.62);
    float h = barHeight(fi, t);
    float ly = (q.y + 0.86) / h;
    // Glass reads deeper near the plate and clearer towards the top.
    vec3 deep = base * mix(vec3(0.78, 0.86, 0.92), vec3(1.0), saturate(ly));
    // A soft vertical sheen on the front face, and a bright rim at grazing angles.
    float streak = smoothstep(0.05, 0.0, abs(lx + 0.08)) * smoothstep(0.3, 0.8, qn.z) * smoothstep(0.04, 0.2, ly) * smoothstep(0.98, 0.8, ly);
    vec3 v = normalize(uCamPos - p);
    float rim = pow(1.0 - saturate(dot(n, v)), 2.0);
    vec3 col = mix(deep, vec3(1.0), streak * 0.8);
    return mix(col, vec3(1.0), rim * 0.35);
  }
  return base;
}
`,
};
