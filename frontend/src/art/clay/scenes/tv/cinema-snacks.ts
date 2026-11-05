import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * Cinema snacks: chunky 3D glasses leaning on a striped-straw soda cup next to
 * a candy box. A sheen sweeps across the red and cyan lenses while the straw
 * turns slowly in its lid.
 */
export const tvCinemaSnacks: ClaySceneDef = {
  id: 'tv-cinema-snacks',
  workspace: 'tv',
  title: 'Cinema snacks',
  loop: 6,
  still: 2.6,
  floor: -1.0,
  camera: { position: [1.4, 1.45, 6.2], target: [0.05, -0.06, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.coral, gloss: 0.3 },              // 0 cup
    { color: CLAY.cream, gloss: 0.35 },             // 1 lid
    { color: CLAY.white, gloss: 0.3 },              // 2 straw (printed stripes)
    { color: CLAY.ink, gloss: 0.4 },                // 3 glasses frame
    { color: CLAY.red, gloss: 0.85, glow: 0.3 },    // 4 left lens
    { color: CLAY.aqua, gloss: 0.85, glow: 0.3 },   // 5 right lens
    { color: CLAY.lemon, gloss: 0.3 },              // 6 candy box
    { color: CLAY.mint, gloss: 0.55 },              // 7 candy
    { color: CLAY.pink, gloss: 0.55 },              // 8 candy
  ],
  glsl: `
const vec3 CUP = vec3(-0.18, -0.2, -0.32);
const float CUP_H = 0.8;

float rect2(vec2 p, vec2 b, float r){ vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }

/** Extrude a 2D distance along z with rounded edges of radius e. */
float extrudeRound(float d2, float z, float h, float e){
  vec2 w = vec2(d2 + e, abs(z) - h + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}

/** Upright tapered tub: bottom radius rb, top radius rt, half-height h, edge round e. */
float sdTub(vec3 p, float rb, float rt, float h, float e){
  float k = (rt - rb) / (2.0 * h);
  float r = mix(rb, rt, saturate(p.y / (2.0 * h) + 0.5));
  vec2 d = vec2((length(p.xz) - r + e) / sqrt(1.0 + k * k), abs(p.y) - h + e);
  return min(max(d.x, d.y), 0.0) + length(max(d, 0.0)) - e;
}

/** Glasses-local space: frame in xy facing +z, leaning back onto the cup. */
vec3 glassesSpace(vec3 p){
  vec3 q = p - vec3(-0.14, -0.68, 0.3);
  q.xz = rot2(0.1) * q.xz;
  q.yz = rot2(-0.22) * q.yz;
  return q;
}

/** Straw space: turns slowly about the cup axis. */
vec3 strawSpace(vec3 p, float t){
  vec3 s = p - vec3(CUP.x, CUP.y + CUP_H, CUP.z);
  s.xz = rot2(0.6 * sin(t * TAU / 6.0)) * s.xz;
  return s;
}

/** Candy box space: standing to the right, turned a little. */
vec3 boxSpace(vec3 p){
  vec3 b = p - vec3(0.95, -0.52, -0.05);
  b.xz = rot2(-0.4) * b.xz;
  return b;
}

vec2 sceneMap(vec3 p, float t){
  // Soda cup, lid and a bent straw.
  vec3 c = p - CUP;
  vec2 res = vec2(sdTub(c, 0.4, 0.52, CUP_H, 0.06), 0.0);
  vec3 l = c - vec3(0.0, CUP_H + 0.04, 0.0);
  float lid = smin(sdCylinder(l, 0.57, 0.06, 0.05), sdEllipsoid(l - vec3(0.0, 0.05, 0.0), vec3(0.46, 0.13, 0.46)), 0.05);
  res = opU(res, vec2(lid, 1.0));
  vec3 s = strawSpace(p, t);
  float straw = min(sdCapsule(s, vec3(0.08, -0.1, 0.0), vec3(0.1, 0.48, 0.0), 0.065),
                    sdCapsule(s, vec3(0.1, 0.48, 0.0), vec3(0.34, 0.66, 0.0), 0.065));
  res = opU(res, vec2(straw, 2.0));

  // Candy box with sweets peeking out of the top.
  vec3 b = boxSpace(p);
  res = opU(res, vec2(sdRoundBox(b, vec3(0.28, 0.48, 0.2), 0.07), 6.0));
  for (int i = 0; i < 3; i++){
    float fi = float(i);
    vec3 cp = b - vec3(-0.14 + fi * 0.14, 0.48 + 0.04 * float(i == 1), 0.02 * (fi - 1.0));
    res = opU(res, vec2(sdSphere(cp, 0.135), i == 1 ? 8.0 : 7.0));
  }

  // Chunky 3D glasses: frame with a nose notch, recessed lenses, arms hugging the cup.
  vec3 g = glassesSpace(p);
  float fr = sdPanel(g, vec2(0.82, 0.31), 0.075, 0.15);
  fr = smax(fr, -(length(g.xy - vec2(0.0, -0.37)) - 0.17), 0.05);
  vec2 lp = vec2(abs(g.x) - 0.39, g.y + 0.01);
  float win = rect2(lp, vec2(0.27, 0.19), 0.09);
  fr = smax(fr, -win, 0.025);
  vec3 ga = vec3(abs(g.x), g.y, g.z);
  fr = min(fr, sdCapsule(ga, vec3(0.76, 0.18, -0.04), vec3(0.74, 0.16, -0.95), 0.05));
  res = opU(res, vec2(fr, 3.0));
  float lens = extrudeRound(win, g.z, 0.035, 0.02);
  res = opU(res, vec2(lens, g.x < 0.0 ? 4.0 : 5.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 4.0 || m == 5.0){
    // A diagonal sheen sweeps across both lenses once per loop.
    vec3 g = glassesSpace(p);
    float u = g.x * 0.85 + g.y * 1.1;
    float c = mix(-1.15, 1.15, fract(t / 6.0));
    float band = 1.0 - smoothstep(0.03, 0.09, abs(u - c));
    float thin = 1.0 - smoothstep(0.01, 0.03, abs(u - c + 0.16));
    vec3 col = base * (0.88 + 0.5 * (g.y + 0.2));
    return mix(col, vec3(1.0), max(band * 0.8, thin * 0.55));
  }
  if (m == 0.0){
    // A wavy cream band around the cup.
    vec3 c = p - CUP;
    float a = atan(c.z, c.x);
    float y = c.y - 0.12 - 0.035 * sin(a * 6.0);
    float band = 1.0 - smoothstep(0.1, 0.115, abs(y));
    return mix(base, vec3(1.0, 0.96, 0.9), band * step(abs(n.y), 0.8));
  }
  if (m == 2.0){
    // Candy stripes along the straw.
    vec3 s = strawSpace(p, t);
    float st = step(0.5, fract((s.y + s.x * 0.7) * 5.0));
    return mix(base, vec3(0.94, 0.42, 0.38), st);
  }
  if (m == 6.0){
    // Vertical cream stripes on the box sides.
    vec3 b = boxSpace(p);
    float st = step(0.5, fract((b.x + b.z) * 3.2 + 0.25)) * step(abs(n.y), 0.6);
    return mix(base, vec3(1.0, 0.97, 0.9), st * 0.9);
  }
  return base;
}
`,
};
