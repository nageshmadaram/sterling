import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * One large, pale glass music note floating and swaying gently, with two small
 * sparkles circling it (one passes behind while the other passes in front).
 */
export const radioGlassNote: ClaySceneDef = {
  id: 'radio-glass-note',
  workspace: 'radio',
  title: 'Glass note',
  loop: 6,
  still: 0.9,
  floor: -1.42,
  camera: { position: [0.72, 0.98, 5.35], target: [0.05, -0.06, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: '#dcedfb', gloss: 0.95, glow: 0.14 }, // 0 glass note, faint sky tint
    { color: CLAY.lemon, gloss: 0.6, glow: 0.55 }, // 1 sparkles
  ],
  glsl: `
// Note-local frame: head low left, stem on its right, flag from the stem top.
vec3 noteSpace(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.08, 0.05 * sin(a), 0.0);
  q.xz = rot2(0.32 * sin(a + 0.6)) * q.xz;
  q.xy = rot2(0.05 * sin(a)) * q.xy;
  return q;
}

// Tapered round tube along a circular arc: the note's flag.
float flagDist(vec3 q){
  const float R = 0.5;
  const float A0 = 1.4;   // start angle (stem top)
  const float A1 = -1.0;  // end angle (curled tail)
  vec2 c = q.xy - vec2(0.0, 0.47);
  float ang = atan(c.y, c.x);
  vec2 pt; float s;
  if (ang < A0 && ang > A1){
    pt = R * vec2(cos(ang), sin(ang));
    s = (A0 - ang) / (A0 - A1);
  } else {
    vec2 pa = R * vec2(cos(A0), sin(A0));
    vec2 pb = R * vec2(cos(A1), sin(A1));
    bool nearA = length(c - pa) < length(c - pb);
    pt = nearA ? pa : pb;
    s = nearA ? 0.0 : 1.0;
  }
  float r = mix(0.105, 0.05, s);
  return length(vec3(c - pt, q.z)) - r;
}

// Round cone along +y from r1 at the origin to r2 at height h (exact distance).
float sparkArm(vec3 p, float r1, float r2, float h){
  float b = (r1 - r2) / h;
  float a = sqrt(1.0 - b * b);
  vec2 q = vec2(length(p.xz), p.y);
  float k = dot(q, vec2(-b, a));
  if (k < 0.0) return length(q) - r1;
  if (k > a * h) return length(q - vec2(0.0, h)) - r2;
  return dot(q, vec2(a, b)) - r1;
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = noteSpace(p, t);

  // Glass note: tilted oval head, stem, flag, blended into one piece.
  vec3 h = q - vec3(-0.25, -0.62, 0.0);
  h.xy = rot2(-0.45) * h.xy;
  float head = sdEllipsoid(h, vec3(0.41, 0.29, 0.27));
  float stem = sdCapsule(q, vec3(0.08, -0.52, 0.0), vec3(0.08, 0.98, 0.0), 0.075);
  float note = smin(head, stem, 0.09);
  note = smin(note, flagDist(q - vec3(0.08, 0.0, 0.0)), 0.06);
  vec2 res = vec2(note, 0.0);

  // Two sparkles orbiting on a tilted ring, opposite each other.
  float a = t * TAU / 6.0;
  for (int i = 0; i < 2; i++){
    float ph = a + float(i) * PI;
    vec3 c = vec3(0.1 + 0.94 * cos(ph), 0.1 + 0.3 * sin(ph), 0.6 * sin(ph));
    vec3 s = p - c;
    float tw = 0.85 + 0.2 * sin(a * 2.0 + float(i) * 2.0);
    s.xy = rot2(0.25 * sin(ph)) * s.xy;
    s /= tw;
    // Fold into one arm: a round cone thinning to a soft point (four-point star).
    s.xy = abs(s.xy);
    if (s.x > s.y) s.xy = s.yx;
    float star = sparkArm(s, 0.08, 0.026, 0.21);
    res = opU(res, vec2(star * tw, 1.0));
  }
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m < 0.5){
    vec3 v = normalize(uCamPos - p);
    float edge = 1.0 - saturate(dot(n, v));
    // Thicker glass at grazing angles reads a deeper sky tint; the face stays clear.
    vec3 col = mix(base, base * vec3(0.6, 0.78, 0.96), smoothstep(0.3, 0.95, edge) * 0.75);
    // Lower half a touch deeper, as if light pools in the head.
    col *= mix(vec3(0.9, 0.95, 1.0), vec3(1.0), smoothstep(-0.9, 0.2, p.y));
    // Crisp window reflection and a bright fresnel lip.
    vec3 r = reflect(-v, n);
    float band = smoothstep(0.5, 0.58, r.y) * smoothstep(0.86, 0.78, r.y) * smoothstep(-0.2, 0.3, r.x + 0.2);
    col = mix(col, vec3(1.0), band * 0.7);
    col = mix(col, vec3(1.0), pow(edge, 5.0) * 0.5);
    return col;
  }
  return base;
}
`,
};
