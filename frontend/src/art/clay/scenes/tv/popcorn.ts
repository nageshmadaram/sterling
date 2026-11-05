import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A striped popcorn bucket heaped with lumpy puffs that hop in turn, next to
 * a soda cup with a lid and a bendy straw.
 */
export const tvPopcorn: ClaySceneDef = {
  id: 'tv-popcorn',
  workspace: 'tv',
  title: 'Popcorn and drink',
  loop: 6,
  still: 0.5,
  floor: -1.0,
  camera: { position: [1.2, 1.35, 5.6], target: [0.1, -0.1, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.red, gloss: 0.3 },   // 0 bucket (stripes)
    { color: CLAY.cream, gloss: 0.2 }, // 1 bucket rim
    { color: CLAY.white, gloss: 0.15 }, // 2 popcorn (buttery tint)
    { color: CLAY.sky, gloss: 0.35 },  // 3 cup (band)
    { color: CLAY.white, gloss: 0.3 }, // 4 lid
    { color: CLAY.pink, gloss: 0.45 }, // 5 straw (stripes)
  ],
  glsl: `
// Vertical frustum, radius r1 at the bottom and r2 at the top, half-height h, edge rounding e.
float sdTaper(vec3 p, float r1, float r2, float h, float e){
  float r = mix(r1, r2, saturate((p.y + h) / (2.0 * h)));
  float k = (r2 - r1) / (2.0 * h);
  vec2 d = vec2((length(p.xz) - r + e) * inversesqrt(1.0 + k * k), abs(p.y) - h + e);
  return min(max(d.x, d.y), 0.0) + length(max(d, 0.0)) - e;
}

// A popcorn puff: a sphere with small soft lobes (scaled to stay a safe bound).
float sdPuff(vec3 c, float r, float s){
  float bump = sin(c.x * 19.0 + s) * sin(c.y * 17.0 + s * 2.0) * sin(c.z * 18.0 + s * 3.0);
  return (length(c) - r + 0.03 * bump) * 0.65;
}

vec2 sceneMap(vec3 p, float t){
  float a = t * TAU / 6.0;
  // Bucket, standing on the floor, top at y = 0.15.
  vec3 b = p - vec3(-0.35, -0.42, 0.05);
  vec2 res = vec2(sdTaper(b, 0.43, 0.6, 0.57, 0.06), 0.0);
  res = opU(res, vec2(sdTorus(b - vec3(0.0, 0.56, 0.0), 0.6, 0.055), 1.0));
  // Heap of puffs above the rim; each hops on its own beat.
  vec3 h = b - vec3(0.0, 0.62, 0.0);
  if (length(h - vec3(0.0, 0.2, 0.0)) - 1.0 < res.x){
    float pop = 1e5;
    // A ring of six puffs over the rim...
    for (int i = 0; i < 6; i++){
      float fi = float(i);
      float ang = fi * 1.0472 + 0.4;
      vec3 c = vec3(0.4 * cos(ang), 0.04 + 0.05 * sin(fi * 2.3), 0.4 * sin(ang));
      c.y += 0.12 * pow(saturate(sin(a - fi * 1.0472)), 3.0);
      pop = smin(pop, sdPuff(h - c, 0.19, fi), 0.04);
    }
    // ...three heaped on top...
    for (int i = 0; i < 3; i++){
      float fi = float(i);
      float ang = fi * 2.094 + 1.2;
      vec3 c = vec3(0.15 * cos(ang), 0.28 + 0.04 * fi, 0.15 * sin(ang));
      c.y += 0.2 * pow(saturate(sin(a - fi * 2.094 - 0.5)), 3.0);
      pop = smin(pop, sdPuff(h - c, 0.2, fi + 6.0), 0.04);
    }
    // ...and one tumbling over the front rim.
    pop = smin(pop, sdPuff(h - vec3(0.26, -0.13, 0.5), 0.16, 9.0), 0.04);
    res = opU(res, vec2(pop, 2.0));
  }
  // Soda cup with a domed lid and a bent straw.
  vec3 c = p - vec3(0.75, -0.53, -0.3);
  res = opU(res, vec2(sdTaper(c, 0.25, 0.32, 0.46, 0.05), 3.0));
  vec3 l = c - vec3(0.0, 0.48, 0.0);
  res = opU(res, vec2(smin(sdCylinder(l, 0.35, 0.04, 0.03), sdEllipsoid(l, vec3(0.28, 0.1, 0.28)), 0.04), 4.0));
  float sway = 0.04 * sin(a);
  vec3 s0 = vec3(0.04, 0.0, 0.0), s1 = vec3(0.06 + sway, 0.5, 0.0), s2 = vec3(0.24 + sway, 0.62, 0.02);
  res = opU(res, vec2(min(sdCapsule(l, s0, s1, 0.04), sdCapsule(l, s1, s2, 0.04)), 5.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 0.0){
    // Wide red and cream stripes around the bucket.
    vec3 b = p - vec3(-0.35, -0.42, 0.05);
    float ang = atan(b.z, b.x) / TAU * 10.0;
    float st = smoothstep(0.22, 0.28, abs(fract(ang) - 0.5));
    return mix(base, vec3(0.98, 0.96, 0.92), st);
  }
  if (m == 2.0){
    // Buttery patches on the puffs.
    float k = sin(p.x * 11.0) * sin(p.y * 10.0 + 1.0) * sin(p.z * 12.0);
    return mix(base, vec3(0.97, 0.84, 0.45), 0.2 + 0.4 * smoothstep(0.2, 0.7, k));
  }
  if (m == 3.0){
    // Pale band around the cup.
    float y = p.y + 0.53;
    float band = smoothstep(0.1, 0.12, abs(y - 0.02));
    return mix(vec3(0.98, 0.96, 0.92), base, band);
  }
  if (m == 5.0){
    // Candy stripes along the straw.
    float s = fract((p.y + p.x) * 7.0);
    return mix(base, vec3(1.0), step(0.5, s));
  }
  return base;
}
`,
};
