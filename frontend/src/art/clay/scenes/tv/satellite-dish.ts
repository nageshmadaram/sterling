import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A small banded pastel planet wearing a tilted ring, with a tiny moon
 * circling it once per loop and leaving a short dotted trail.
 */
export const tvSatelliteDish: ClaySceneDef = {
  id: 'tv-satellite-dish',
  workspace: 'tv',
  title: 'Orbiter',
  loop: 8,
  still: 1.0,
  floor: -1.3,
  camera: { position: [1.2, 1.4, 7.3], target: [0, 0.0, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.lilac, gloss: 0.35 }, // 0 planet (bands + spot)
    { color: CLAY.peach, gloss: 0.3 },  // 1 ring (two-tone)
    { color: CLAY.mint, gloss: 0.4 },   // 2 moon
    { color: CLAY.mint, gloss: 0.3 },   // 3 trail dots (paled in sceneColor)
  ],
  glsl: `
// The ring plane: tipped toward the viewer and rolled a little.
vec3 ringFrame(vec3 p){
  vec3 q = p;
  q.xy = rot2(0.32) * q.xy;
  q.yz = rot2(0.42) * q.yz;
  return q;
}

// Moon position at phase a: an orbit tipped like the ring but not rolled, so the two cross.
vec3 moonPos(float a){
  vec3 m = vec3(1.55 * cos(a), 0.0, 1.55 * sin(a));
  m.yz = rot2(-0.38) * m.yz;
  return m;
}

vec2 sceneMap(vec3 p, float t){
  float a = t * TAU / 8.0;
  vec3 c = p - vec3(0.0, 0.06 * sin(a), 0.0);
  // Planet.
  vec2 res = vec2(sdSphere(c, 0.72), 0.0);
  // Flat ring: a rounded radial strip revolved about the ring axis.
  vec3 r = ringFrame(c);
  vec2 rv = vec2(length(r.xz) - 1.13, r.y);
  rv.x -= clamp(rv.x, -0.17, 0.17);
  res = opU(res, vec2(length(rv) - 0.045, 1.0));
  // Moon and a short trail of shrinking dots behind it.
  res = opU(res, vec2(sdSphere(c - moonPos(a), 0.15), 2.0));
  for (int i = 1; i < 4; i++){
    float fi = float(i);
    res = opU(res, vec2(sdSphere(c - moonPos(a - fi * 0.27), 0.095 - fi * 0.017), 3.0));
  }
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  float a = t * TAU / 8.0;
  vec3 c = p - vec3(0.0, 0.06 * sin(a), 0.0);
  if (m == 0.0){
    // Soft latitude bands that follow the ring tilt, plus a turning storm spot.
    vec3 q = ringFrame(c);
    float band = smoothstep(0.35, 0.5, abs(fract(q.y / 0.72 * 2.2 + 0.15) - 0.5) * 2.0);
    vec3 pink = vec3(0.953, 0.651, 0.784);
    vec3 col = mix(base, mix(base, pink, 0.65), band);
    vec3 s = q; s.xz = rot2(a) * s.xz;
    vec3 sd = s / 0.72 - normalize(vec3(0.0, -0.3, 1.0));
    float spot = 1.0 - smoothstep(0.1, 0.14, length(sd * vec3(0.65, 1.2, 1.0)));
    return mix(col, mix(base, vec3(1.0), 0.45), spot);
  }
  if (m == 1.0){
    // Pale inner band, a thin gap line, peach outer band.
    float rr = length(ringFrame(c).xz);
    vec3 col = mix(mix(base, vec3(1.0), 0.5), base, smoothstep(1.07, 1.09, rr));
    float gap = 1.0 - smoothstep(0.008, 0.016, abs(rr - 1.08));
    return mix(col, base * 0.82, gap);
  }
  if (m == 3.0) return mix(base, vec3(1.0), 0.45);
  return base;
}
`,
};
