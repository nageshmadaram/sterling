import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * Speaker buddy: a little clay robot whose whole body is a speaker box. Its
 * woofer is the mouth, two tweeters are the eyes, and it bobs to a calm beat
 * while the antenna light pulses in time.
 */
export const radioRobot: ClaySceneDef = {
  id: 'radio-robot',
  workspace: 'radio',
  title: 'Speaker buddy',
  loop: 4,
  still: 0.5,
  floor: -1.1,
  camera: { position: [1.7, 1.1, 7.2], target: [0.0, 0.02, 0], fov: 25.5 },
  customColor: true,
  materials: [
    { color: CLAY.sky, gloss: 0.3 },              // 0 cabinet body
    { color: CLAY.ink, gloss: 0.3 },              // 1 woofer cone
    { color: CLAY.cream, gloss: 0.35 },           // 2 woofer surround, eye rims
    { color: CLAY.slate, gloss: 0.6 },            // 3 dust cap
    { color: CLAY.night, gloss: 0.85 },           // 4 tweeter eyes
    { color: CLAY.white, gloss: 0.5, glow: 0.7 }, // 5 eye sparkle
    { color: CLAY.pink, gloss: 0.2 },             // 6 cheeks
    { color: CLAY.slate, gloss: 0.35 },           // 7 legs, arms, antenna stalk
    { color: CLAY.orange, gloss: 0.4, glow: 0.8 }, // 8 antenna light
    { color: CLAY.coral, gloss: 0.3 },            // 9 feet, hands
  ],
  glsl: `
// Beat helpers: one beat per second, four per loop.
float beatPhase(float t){ return fract(t); }
// 1 on the downbeat, falling away quickly.
float beatHit(float t){ float f = beatPhase(t); return pow(max(0.0, 1.0 - min(f, 1.0 - f) * 4.0), 2.0); }

vec2 sceneMap(vec3 p, float t){
  float f = beatPhase(t);
  float hit = beatHit(t);
  float bob = 0.11 * sin(PI * f);
  float lean = 0.07 * sin(t * TAU / 2.0);
  vec2 c = vec2(0.0, -0.02 + bob);

  // Feet stay planted on the floor.
  vec3 ft = p - vec3(0.0, -1.0, 0.06); ft.x = abs(ft.x) - 0.32;
  vec2 res = vec2(sdRoundBox(ft, vec3(0.17, 0.08, 0.24), 0.08), 9.0);

  // Hips follow the leaning, bobbing body; legs stretch between.
  mat2 back = rot2(-lean);
  vec2 hl = c + back * vec2(-0.3, -0.62);
  vec2 hr = c + back * vec2(0.3, -0.62);
  res = opU(res, vec2(sdCapsule(p, vec3(-0.32, -0.95, 0.06), vec3(hl, 0.0), 0.075), 7.0));
  res = opU(res, vec2(sdCapsule(p, vec3(0.32, -0.95, 0.06), vec3(hr, 0.0), 0.075), 7.0));

  // Body frame: lean, then a soft squash on each downbeat.
  vec3 b = p - vec3(c, 0.0);
  b.xy = rot2(lean) * b.xy;
  vec3 sq = vec3(1.0 + 0.05 * hit, 1.0 - 0.07 * hit, 1.0 + 0.03 * hit);
  b /= sq;
  float k = min(sq.x, min(sq.y, sq.z));

  // Speaker cabinet with the woofer dish carved into its face.
  float box = sdRoundBox(b, vec3(0.62, 0.74, 0.44), 0.22);
  vec3 wc = b - vec3(0.0, -0.21, 0.44);
  float dish = sdSphere(wc - vec3(0.0, 0.0, 0.92 - 0.03 * hit), 0.975);
  float body = smax(box, -dish, 0.03);
  res = opU(res, vec2(body * k, -dish > box - 0.004 ? 1.0 : 0.0));
  // Surround ring and the pumping dust cap.
  res = opU(res, vec2(sdTorus(wc.xzy, 0.34, 0.055) * k, 2.0));
  res = opU(res, vec2(sdSphere(wc - vec3(0.0, 0.0, -0.06 + 0.04 * hit), 0.13) * k, 3.0));

  // Tweeter eyes with rims and a sparkle, mirrored.
  vec3 e = b - vec3(0.0, 0.37, 0.44); e.x = abs(e.x) - 0.26;
  res = opU(res, vec2(sdSphere(e - vec3(0.0, 0.0, -0.04), 0.115) * k, 4.0));
  res = opU(res, vec2(sdTorus(e.xzy, 0.125, 0.032) * k, 2.0));
  res = opU(res, vec2(sdSphere(e - vec3(-0.04, 0.045, 0.055), 0.03) * k, 5.0));
  // Blushing cheeks.
  vec3 ch = b - vec3(0.0, 0.16, 0.47); ch.x = abs(ch.x) - 0.44;
  res = opU(res, vec2(sdEllipsoid(ch, vec3(0.08, 0.045, 0.03)) * k, 6.0));

  // Stubby arms that lift on the upbeat.
  vec3 a = b; a.x = abs(a.x);
  vec3 sh = vec3(0.6, -0.02, 0.0);
  float lift = 0.45 * sin(PI * f);
  vec3 hand = sh + vec3(0.26 * cos(-0.95 + lift), 0.26 * sin(-0.95 + lift), 0.06);
  res = opU(res, vec2(sdCapsule(a, sh, hand, 0.065) * k, 7.0));
  res = opU(res, vec2(sdSphere(a - hand, 0.1) * k, 9.0));

  // Antenna: a short stalk that sways a beat behind, tipped with a light.
  float sway = 0.09 * sin(t * TAU / 2.0 - 1.1);
  vec3 tip = vec3(0.06 + sway, 1.1, 0.0);
  res = opU(res, vec2(sdCapsule(b, vec3(0.0, 0.68, 0.0), tip, 0.035) * k, 7.0));
  res = opU(res, vec2(sdSphere(b - tip, 0.095) * k, 8.0));
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 8.0) return base * mix(0.75, 1.25, beatHit(t));
  if (m == 1.0){
    // Faint concentric ridges on the cone.
    float r = length(p.xy - vec2(0.0, -0.21));
    return base * (0.9 + 0.1 * smoothstep(0.3, 0.7, abs(fract(r * 18.0) - 0.5) * 2.0));
  }
  return base;
}
`,
};
