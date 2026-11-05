import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chunky clay pie chart whose smallest slice slides out, a curved arrow rising beside it. */
export const kitePieArrow: ClaySceneDef = {
  id: 'kite-pie-arrow',
  workspace: 'kite',
  title: 'Pie chart and arrow',
  loop: 6,
  still: 2.4,
  floor: -1.12,
  camera: { position: [1.9, 3.1, 8.3], target: [0.45, 0.12, 0], fov: 30 },
  materials: [
    { color: CLAY.sky, gloss: 0.3 },   // 0 half slice
    { color: CLAY.lilac, gloss: 0.3 }, // 1 large slice
    { color: CLAY.coral, gloss: 0.35 }, // 2 sliding slice
    { color: 'up', gloss: 0.5 },       // 3 arrow
  ],
  glsl: `
// 2D slice: a disc of radius r kept within the sector |angle| < a around +x (a <= PI/2).
float sdSlice2(vec2 p, float r, float a){
  p.y = abs(p.y);
  vec2 dir = vec2(cos(a), sin(a));
  float disc = length(p) - r;
  float edge = length(p - dir * clamp(dot(p, dir), 0.0, r));
  float side = dir.x * p.y - dir.y * p.x;
  return max(disc, side > 0.0 ? edge : -edge);
}
// Extrude a 2D distance d2 to half-height h with every edge rounded by e.
float extrudeY(float d2, float y, float h, float e){
  vec2 w = vec2(d2 + e, abs(y) - h + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}
// One pie slice centred on angle mid (xz plane), pushed out along its bisector by o.
float slice(vec3 p, float mid, float ha, float o){
  vec2 q = rot2(mid) * p.xz;
  q.x -= o;
  return extrudeY(sdSlice2(q, 0.95, ha), p.y, 0.24, 0.08);
}
// Isosceles triangle in 2D: base on y=0 from -w..w, apex at (0,h).
float sdTri2(vec2 p, float w, float h){
  p.x = abs(p.x);
  vec2 a = vec2(w, 0.0), e = vec2(-w, h);
  vec2 pa = p - a;
  vec2 d1 = pa - e * saturate(dot(pa, e) / dot(e, e));
  vec2 d2 = vec2(p.x - min(p.x, w), p.y);
  float d = sqrt(min(dot(d1, d1), dot(d2, d2)));
  bool inside = p.y > 0.0 && (p.x * h + p.y * w) < w * h;
  return inside ? -d : d;
}
// Curved growth arrow in its own xy plane: an arc stroke ending in a chunky head.
float sdCurveArrow(vec3 p, float grow){
  vec2 c = vec2(-0.9, 1.0);
  float R = 1.15;
  float a0 = radians(-100.0);
  float a1 = radians(-38.0) + grow;
  vec2 v = p.xy - c;
  float mid = 0.5 * (a0 + a1), hw = 0.5 * (a1 - a0);
  vec2 vr = rot2(mid) * v;
  float ang = clamp(atan(vr.y, vr.x), -hw, hw) + mid;
  float stroke = length(v - R * vec2(cos(ang), sin(ang))) - 0.105;
  vec2 tip = c + R * vec2(cos(a1), sin(a1));
  vec2 tan2 = vec2(-sin(a1), cos(a1));
  vec2 h = p.xy - tip;
  h = vec2(dot(h, vec2(tan2.y, -tan2.x)), dot(h, tan2));
  float head = sdTri2(h + vec2(0.0, 0.02), 0.28, 0.36);
  float d2 = smin(stroke, head - 0.03, 0.04);
  float e = 0.06;
  vec2 w = vec2(d2 + e, abs(p.z) - 0.1 + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}

vec2 sceneMap(vec3 p, float t){
  float ph = t * TAU / 6.0;
  float s = ease(wave(ph, 1.0));
  // Pie floats a little above the floor, tipped toward the viewer.
  vec3 q = p - vec3(-0.2, -0.55, 0.15);
  q.yz = rot2(0.5) * q.yz;
  q.xz = rot2(-0.25) * q.xz;
  vec2 res = vec2(slice(q, radians(256.0), radians(90.0), 0.015), 0.0);
  res = opU(res, vec2(slice(q, radians(40.0), radians(54.0), 0.015), 1.0));
  vec3 qs = q - vec3(0.0, 0.05 * s, 0.0);
  res = opU(res, vec2(slice(qs, radians(130.0), radians(36.0), 0.015 + 0.24 * s), 2.0));
  // Arrow rises behind and to the right, its head climbing as the slice pulls out.
  const float S = 1.2;
  vec3 a = p - vec3(0.9, -0.1, -0.5);
  a.xz = rot2(0.2) * a.xz;
  res = opU(res, vec2(sdCurveArrow(a / S, radians(22.0) * s) * S, 3.0));
  return res;
}
`,
};
