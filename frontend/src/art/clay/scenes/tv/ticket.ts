import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A thick clay admission ticket with notched ends and a perforated stub,
 * floating and gently rocking over its shadow.
 */
export const tvTicket: ClaySceneDef = {
  id: 'tv-ticket',
  workspace: 'tv',
  title: 'Movie ticket',
  loop: 6,
  still: 0.9,
  floor: -1.05,
  camera: { position: [1.4, 1.3, 6.8], target: [0.16, -0.02, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.coral, gloss: 0.3 },  // 0 ticket card
    { color: CLAY.lemon, gloss: 0.45 }, // 1 raised star
  ],
  glsl: `
// Ticket outline (half extents), corner radius, half thickness, edge round.
const vec2 TK = vec2(1.22, 0.64);
const float TK_R = 0.12;
const float TK_H = 0.11;
const float TK_E = 0.06;
const float TK_PERF = 0.5;

/** Ticket-local space: float, rock about the vertical and tilt a little. */
vec3 ticketSpace(vec3 p, float t){
  float a = t * TAU / 6.0;
  vec3 q = p - vec3(0.0, 0.08 + 0.1 * sin(a), 0.0);
  q.xz = rot2(0.55 * sin(a)) * q.xz;
  q.yz = rot2(0.16 * cos(a)) * q.yz;
  q.xy = rot2(-0.16 + 0.05 * sin(a + 1.0)) * q.xy;
  return q;
}

float rect2(vec2 p, vec2 b, float r){ vec2 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; }

/** Extrude a 2D distance along z with rounded edges of radius e. */
float extrudeRound(float d2, float z, float h, float e){
  vec2 w = vec2(d2 + e, abs(z) - h + e);
  return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)) - e;
}

/** Five-point star, tip up: fold into one mirrored sector, distance to its edge. */
float star2(vec2 p, float R, float r){
  float an = PI / 5.0;
  float a = mod(atan(p.x, p.y) + an, 2.0 * an) - an;
  vec2 q = length(p) * vec2(abs(sin(a)), cos(a));
  vec2 tip = vec2(0.0, R);
  vec2 e = vec2(r * sin(an), r * cos(an)) - tip;
  vec2 w = q - tip;
  float h = saturate(dot(w, e) / dot(e, e));
  return length(w - e * h) * sign(e.x * w.y - e.y * w.x);
}

float ticket2(vec2 p){
  float d = rect2(p, TK, TK_R);
  // Round bites out of both short ends.
  d = smax(d, -(length(vec2(abs(p.x) - TK.x, p.y)) - 0.2), 0.05);
  // Small bites where the stub tears off.
  d = smax(d, -(length(vec2(p.x - TK_PERF, abs(p.y) - TK.y)) - 0.12), 0.04);
  return d;
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = ticketSpace(p, t);
  vec2 res = vec2(extrudeRound(ticket2(q.xy), q.z, TK_H, TK_E), 0.0);
  // Raised star on the face (bounded so the fold math runs only near it).
  vec3 s = q - vec3(-0.36, 0.0, TK_H + 0.01);
  if (length(s) < 0.6){
    float st = extrudeRound(star2(s.xy, 0.4, 0.18), s.z, 0.05, 0.035);
    res = opU(res, vec2(st, 1.0));
  }
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m != 0.0) return base;
  vec3 q = ticketSpace(p, t);
  // Only print on the flat front and back faces.
  float face = smoothstep(TK_H - 0.012, TK_H - 0.002, abs(q.z));
  vec3 ink = vec3(1.0, 0.95, 0.88);
  float ticketD = ticket2(q.xy);
  // Inset border line that follows the notched outline.
  float border = 1.0 - smoothstep(0.012, 0.024, abs(ticketD + 0.11));
  border *= step(q.x, TK_PERF - 0.14);
  // Perforation: a column of short dashes between the card and the stub.
  float dy = fract(q.y * 5.5 + 0.25);
  float dash = (1.0 - smoothstep(0.022, 0.034, abs(q.x - TK_PERF))) * step(0.42, dy) * step(abs(q.y), TK.y - 0.14);
  // Stub: three short printed lines.
  vec2 sp = q.xy - vec2(0.86, 0.0);
  float lines = 0.0;
  for (int i = 0; i < 3; i++){
    float y = 0.2 - float(i) * 0.2;
    float w = i == 1 ? 0.18 : 0.12;
    lines = max(lines, 1.0 - smoothstep(0.03, 0.045, rect2(sp - vec2(0.0, y), vec2(w, 0.0), 0.0)));
  }
  float printed = max(max(border, dash), lines) * face;
  return mix(base, ink, printed * 0.92);
}
`,
};
