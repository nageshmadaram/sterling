/**
 * Shared GLSL for every Sterling Clay scene: shape primitives, operators and a
 * soft "clay" lighting model (wrapped diffuse, soft shadows, ambient occlusion,
 * gentle subsurface and rim light) over a transparent background with a contact
 * shadow on an invisible floor. Written for this project; no third-party code.
 */
export const VERTEX_SHADER = `#version 300 es
in vec2 aPos;
void main(){ gl_Position = vec4(aPos, 0.0, 1.0); }
`;

/** Helpers a scene may call. Kept above the scene so `sceneMap` can use them. */
export const PRELUDE = `#version 300 es
precision highp float;
uniform vec2 uRes;
uniform float uTime;
uniform vec3 uCamPos;
uniform vec3 uCamTarget;
uniform float uFov;
uniform float uFloor;
uniform vec3 uColor[12];
uniform float uGloss[12];
uniform float uGlow[12];
uniform float uDark;
out vec4 fragColor;

#define PI 3.14159265
#define TAU 6.28318531

mat2 rot2(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
float saturate(float x){ return clamp(x, 0.0, 1.0); }
float ease(float x){ x = saturate(x); return x * x * (3.0 - 2.0 * x); }
/** 0..1..0 over one loop; handy for bobbing and breathing. */
float wave(float t, float speed){ return 0.5 - 0.5 * cos(t * speed); }

float sdSphere(vec3 p, float r){ return length(p) - r; }
float sdEllipsoid(vec3 p, vec3 r){ float k0 = length(p / r); float k1 = length(p / (r * r)); return k0 * (k0 - 1.0) / k1; }
float sdRoundBox(vec3 p, vec3 b, float r){ vec3 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r; }
float sdBox(vec3 p, vec3 b){ vec3 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0); }
/** Vertical capped cylinder, radius r, half-height h, edge rounding e. */
float sdCylinder(vec3 p, float r, float h, float e){ vec2 d = vec2(length(p.xz) - r + e, abs(p.y) - h + e); return min(max(d.x, d.y), 0.0) + length(max(d, 0.0)) - e; }
float sdCapsule(vec3 p, vec3 a, vec3 b, float r){ vec3 pa = p - a, ba = b - a; float h = saturate(dot(pa, ba) / dot(ba, ba)); return length(pa - ba * h) - r; }
/** Torus in the xz plane. */
float sdTorus(vec3 p, float R, float r){ vec2 q = vec2(length(p.xz) - R, p.y); return length(q) - r; }
/** Cone with apex at the origin pointing +y, base radius r at y=-h. */
float sdCone(vec3 p, float r, float h){ vec2 q = vec2(r, -h); vec2 w = vec2(length(p.xz), p.y); vec2 a = w - q * saturate(dot(w, q) / dot(q, q)); vec2 b = w - q * vec2(saturate(w.x / q.x), 1.0); float k = sign(q.y); float d = min(dot(a, a), dot(b, b)); float s = max(k * (w.x * q.y - w.y * q.x), k * (w.y - q.y)); return sqrt(d) * sign(s); }
/** Rounded 2D box extruded along z by half-depth d. */
float sdPanel(vec3 p, vec2 size, float d, float r){ vec2 q = abs(p.xy) - size + r; float d2 = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r; vec2 w = vec2(d2, abs(p.z) - d); return min(max(w.x, w.y), 0.0) + length(max(w, 0.0)); }

float smin(float a, float b, float k){ float h = saturate(0.5 + 0.5 * (b - a) / k); return mix(b, a, h) - k * h * (1.0 - h); }
float smax(float a, float b, float k){ return -smin(-a, -b, k); }
/** Union of (distance, material) pairs. */
vec2 opU(vec2 a, vec2 b){ return a.x < b.x ? a : b; }
/** Hollow shell of thickness th. */
float opShell(float d, float th){ return abs(d) - th; }
`;

/** Lighting and the main loop; appended after the scene GLSL. */
export const POSTLUDE = `
vec2 mapAll(vec3 p){ return sceneMap(p, uTime); }

vec3 calcNormal(vec3 p){
  const vec2 k = vec2(1.0, -1.0);
  const float e = 0.0008;
  return normalize(k.xyy * mapAll(p + k.xyy * e).x + k.yyx * mapAll(p + k.yyx * e).x +
                   k.yxy * mapAll(p + k.yxy * e).x + k.xxx * mapAll(p + k.xxx * e).x);
}

float softShadow(vec3 ro, vec3 rd, float mint, float maxt){
  float res = 1.0, t = mint, ph = 1e10;
  for (int i = 0; i < 40; i++){
    float h = mapAll(ro + rd * t).x;
    float y = h * h / (2.0 * ph);
    float d = sqrt(max(h * h - y * y, 0.0));
    res = min(res, 9.0 * d / max(0.0, t - y));
    ph = h;
    t += clamp(h, 0.02, 0.25);
    if (res < 0.002 || t > maxt) break;
  }
  res = saturate(res);
  return res * res * (3.0 - 2.0 * res);
}

float ambientOcclusion(vec3 p, vec3 n){
  float occ = 0.0, sca = 1.0;
  for (int i = 0; i < 5; i++){
    float h = 0.02 + 0.11 * float(i);
    occ += (h - mapAll(p + h * n).x) * sca;
    sca *= 0.9;
  }
  return saturate(1.0 - 2.2 * occ);
}

vec3 toneMap(vec3 c){
  // Filmic curve keeps clay highlights soft instead of clipping.
  c = max(vec3(0.0), c);
  c = (c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14);
  return pow(saturate3(c), vec3(1.0 / 2.2));
}

void main(){
  vec2 uv = (2.0 * gl_FragCoord.xy - uRes) / uRes.y;
  vec3 ro = uCamPos;
  vec3 ww = normalize(uCamTarget - ro);
  vec3 uu = normalize(cross(ww, vec3(0.0, 1.0, 0.0)));
  vec3 vv = cross(uu, ww);
  float fl = 1.0 / tan(radians(uFov) * 0.5);
  vec3 rd = normalize(uv.x * uu + uv.y * vv + fl * ww);

  // March the scene.
  float t = 0.0; vec2 hit = vec2(-1.0);
  for (int i = 0; i < 110; i++){
    vec2 h = mapAll(ro + rd * t);
    if (h.x < 0.0006 * t){ hit = vec2(t, h.y); break; }
    t += h.x;
    if (t > 30.0) break;
  }

  vec3 keyDir = normalize(vec3(-0.55, 0.85, 0.65));
  vec3 fillDir = normalize(vec3(0.8, 0.25, 0.4));
  vec3 keyCol = vec3(1.05, 1.0, 0.94);
  vec3 fillCol = vec3(0.55, 0.62, 0.78);

  if (hit.y < 0.0){
    // Background: transparent, except a soft shadow and contact darkening on the floor.
    float tf = (uFloor - ro.y) / rd.y;
    if (tf > 0.0 && rd.y < 0.0){
      vec3 fp = ro + rd * tf;
      float sh = softShadow(fp + vec3(0.0, 0.002, 0.0), keyDir, 0.02, 8.0);
      float ao = ambientOcclusion(fp, vec3(0.0, 1.0, 0.0));
      float fade = exp(-0.12 * dot(fp.xz, fp.xz));
      // Fade the shadow out before the canvas edge so it never ends in a hard line.
      float edge = max(abs(uv.x) * uRes.y / uRes.x, abs(uv.y));
      float a = saturate((1.0 - sh) * 0.32 + (1.0 - ao) * 0.55) * fade * smoothstep(1.0, 0.78, edge);
      vec3 shade = mix(vec3(0.08, 0.09, 0.12), vec3(0.0), uDark);
      fragColor = vec4(shade * a, a);
      return;
    }
    fragColor = vec4(0.0);
    return;
  }

  vec3 p = ro + rd * hit.x;
  vec3 n = calcNormal(p);
  int m = int(hit.y + 0.5);
  vec3 base = uColor[m];
  ${'${CUSTOM_COLOR}'}
  float gloss = uGloss[m];
  float glow = uGlow[m];

  float occ = ambientOcclusion(p, n);
  float sh = softShadow(p + n * 0.003, keyDir, 0.02, 8.0);
  float wrap = 0.35;
  float dKey = saturate((dot(n, keyDir) + wrap) / (1.0 + wrap));
  float dFill = saturate((dot(n, fillDir) + wrap) / (1.0 + wrap));
  float sky = 0.5 + 0.5 * n.y;
  vec3 v = -rd;
  vec3 hKey = normalize(keyDir + v);
  float spec = pow(saturate(dot(n, hKey)), mix(12.0, 90.0, gloss)) * mix(0.08, 0.6, gloss) * sh;
  float fres = pow(1.0 - saturate(dot(n, v)), 3.0);
  float sss = pow(saturate(1.0 - dot(n, v)), 2.0) * 0.18;

  vec3 col = vec3(0.0);
  col += base * keyCol * dKey * mix(0.35, 1.0, sh) * 1.05;
  col += base * fillCol * dFill * 0.35 * occ;
  col += base * vec3(0.55, 0.6, 0.7) * sky * 0.42 * occ;
  col += base * sss;
  col += vec3(1.0) * spec;
  col += vec3(0.9, 0.95, 1.0) * fres * 0.18 * occ;
  col = mix(col, base * 1.25, glow);
  fragColor = vec4(toneMap(col), 1.0);
}
`;

/** GLSL lacks a vec3 clamp helper in our prelude naming; defined once here. */
export const SATURATE3 = `vec3 saturate3(vec3 x){ return clamp(x, vec3(0.0), vec3(1.0)); }\n`;

/** Assemble a full fragment shader for one scene. */
export function fragmentShader(sceneGlsl: string, customColor: boolean): string {
  const custom = customColor ? 'base = sceneColor(float(m), p, n, base, uTime);' : '';
  return PRELUDE + SATURATE3 + '\n' + sceneGlsl + '\n' + POSTLUDE.replace('${CUSTOM_COLOR}', custom);
}
