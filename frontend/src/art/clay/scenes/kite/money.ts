import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A chunky stack of clay coins beside a short pie chart; the top coin lifts and drops back each loop. */
export const kiteMoney: ClaySceneDef = {
  id: 'kite-money',
  workspace: 'kite',
  title: 'Coins and pie chart',
  loop: 6,
  still: 4.5,
  floor: -1.0,
  camera: { position: [2.2, 3.0, 6.6], target: [0.18, -0.42, 0.1], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.gold, gloss: 0.55 },  // 0 stacked coins
    { color: CLAY.gold, gloss: 0.55 },  // 1 dropping coin
    { color: CLAY.sky, gloss: 0.3 },    // 2 large pie slice
    { color: CLAY.mint, gloss: 0.3 },   // 3 middle pie slice
    { color: 'accent', gloss: 0.4 },    // 4 highlighted slice
  ],
  glsl: `
const vec3 STACK = vec3(-0.66, -1.0, 0.0);
const float COIN_R = 0.5;
const float COIN_H = 0.085;
const float PITCH = 0.172;

vec2 coinJitter(float id){ return 0.035 * vec2(sin(id * 2.3 + 0.4), cos(id * 1.7 + 1.1)); }

/** Stack-local point for resting coin id (six coins, slightly hand-stacked). */
vec3 coinAt(vec3 p, float id){
  vec3 q = p - STACK - vec3(0.0, COIN_H + id * PITCH, 0.0);
  q.xz -= coinJitter(id);
  return q;
}
float stackId(vec3 p){ return clamp(floor((p.y - STACK.y - COIN_H) / PITCH + 0.5), 0.0, 5.0); }
/** Exact-enough stack distance: the nearest coin and its neighbour on the sample's side. */
float sdStack(vec3 p){
  float id = stackId(p);
  float side = sign(p.y - STACK.y - COIN_H - id * PITCH);
  float d = sdCylinder(coinAt(p, id), COIN_R, COIN_H, 0.045);
  float nb = clamp(id + side, 0.0, 5.0);
  return min(d, sdCylinder(coinAt(p, nb), COIN_R, COIN_H, 0.045));
}

/** Coin-local point for the sixth coin: lifts off the stack, floats, drops back and settles. */
vec3 tossLocal(vec3 p, float t){
  float rise = ease((t - 0.4) / 1.5);
  float fall = saturate((t - 2.45) / 0.6);
  float y = 0.78 * rise * (1.0 - fall * fall);
  float b = saturate((t - 3.05) / 0.5);
  y += 0.09 * sin(b * PI) * (1.0 - b * 0.6);
  float tilt = 0.95 * sin(PI * saturate((t - 0.4) / 2.6));
  vec3 q = p - STACK - vec3(0.02, COIN_H + 6.0 * PITCH + y, 0.03);
  q.yz = rot2(-tilt) * q.yz;
  return q;
}

/** Pie slice: bisector angle bis, half-aperture ap, radius r, half-height h, rounded. */
float sdWedge(vec3 p, float bis, float ap, float r, float h){
  vec2 v = rot2(bis - PI * 0.5) * p.xz;
  v.x = abs(v.x);
  vec2 c = vec2(sin(ap), cos(ap));
  float l = length(v) - (r - 0.05);
  float m = length(v - c * clamp(dot(v, c), 0.0, r - 0.05));
  float d2 = max(l, m * sign(c.y * v.x - c.x * v.y));
  vec2 w = vec2(d2, abs(p.y) - (h - 0.05));
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - 0.05;
}

vec2 sceneMap(vec3 p, float t){
  // Coin stack and the dropping coin.
  vec2 res = vec2(sdStack(p), 0.0);
  res = opU(res, vec2(sdCylinder(tossLocal(p, t), COIN_R, COIN_H, 0.045), 1.0));
  // Short pie chart: three slices, the highlighted one pulled out and taller.
  vec3 c = p - vec3(0.78, -1.0, 0.3);
  float pull = 0.13 + 0.06 * sin(t * TAU / 6.0);
  float bA = 3.16, aA = 1.58;  // large slice, left
  float bB = 5.74, aB = 0.96;  // middle slice, back right
  float bC = 1.0, aC = 0.56;   // highlighted slice, front
  res = opU(res, vec2(sdWedge(c - vec3(cos(bA) * 0.04, 0.17, sin(bA) * 0.04), bA, aA, 0.82, 0.17), 2.0));
  res = opU(res, vec2(sdWedge(c - vec3(cos(bB) * 0.04, 0.17, sin(bB) * 0.04), bB, aB, 0.82, 0.17), 3.0));
  res = opU(res, vec2(sdWedge(c - vec3(cos(bC) * pull, 0.26, sin(bC) * pull), bC, aC, 0.82, 0.26), 4.0));
  return res;
}

vec3 coinPrint(vec3 q, vec3 n, vec3 base){
  float r = length(q.xz);
  if (abs(q.y) > COIN_H - 0.02){
    // Face: a pressed ring and a raised centre boss.
    float ring = smoothstep(0.012, 0.0, abs(r - 0.35) - 0.022);
    float boss = smoothstep(0.17, 0.15, r);
    return base * (1.0 - 0.26 * ring) * (1.0 + 0.1 * boss);
  }
  // Edge: fine reeding.
  float a = atan(q.z, q.x);
  float reed = smoothstep(0.3, 0.7, 0.5 + 0.5 * sin(a * 30.0));
  return base * (0.94 + 0.06 * reed);
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 0.0) return coinPrint(coinAt(p, stackId(p)), n, base);
  if (m == 1.0) return coinPrint(tossLocal(p, t), n, base);
  return base;
}
`,
};
