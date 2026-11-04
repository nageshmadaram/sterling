import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/** A soft clay chart window whose candles breathe up and down. */
export const kiteCandles: ClaySceneDef = {
  id: 'kite-candles',
  workspace: 'kite',
  title: 'Candlestick chart',
  loop: 6,
  still: 1.2,
  floor: -1.15,
  camera: { position: [1.7, 1.2, 7.4], target: [0, 0.0, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.paper, gloss: 0.2 },  // 0 window body
    { color: CLAY.cream, gloss: 0.1 },  // 1 screen
    { color: CLAY.mint, gloss: 0.45 },  // 2 rising candle
    { color: CLAY.coral, gloss: 0.45 }, // 3 falling candle
    { color: CLAY.stone, gloss: 0.2 },  // 4 wicks
    { color: 'accent', gloss: 0.5 },    // 5 window dot / trend line
  ],
  glsl: `
vec2 sceneMap(vec3 p, float t){
  vec3 q = p;
  q.xz = rot2(-0.18) * q.xz;
  // Window body and inset screen.
  vec2 res = vec2(sdPanel(q - vec3(0.0, 0.0, 0.0), vec2(1.45, 1.05), 0.12, 0.18), 0.0);
  res = opU(res, vec2(sdPanel(q - vec3(0.0, -0.08, 0.1), vec2(1.28, 0.82), 0.03, 0.1), 1.0));
  // Three title-bar dots.
  for (int i = 0; i < 3; i++){
    vec3 d = q - vec3(-1.18 + float(i) * 0.2, 0.88, 0.13);
    res = opU(res, vec2(sdSphere(d, 0.055), 5.0));
  }
  // Five candles: bodies and wicks rise and fall on their own phase.
  for (int i = 0; i < 5; i++){
    float fi = float(i);
    float x = -0.9 + fi * 0.45;
    float up = mod(fi, 2.0) < 0.5 ? 1.0 : 0.0;
    float y = -0.22 + 0.12 * sin(t * TAU / 6.0 + fi * 1.3) + fi * 0.07;
    float hgt = 0.26 + 0.08 * sin(t * TAU / 3.0 + fi);
    vec3 c = q - vec3(x, y, 0.22);
    float body = sdRoundBox(c, vec3(0.1, hgt, 0.08), 0.06);
    float wick = sdCapsule(c, vec3(0.0, -hgt - 0.2, 0.0), vec3(0.0, hgt + 0.2, 0.0), 0.022);
    res = opU(res, vec2(body, up > 0.5 ? 2.0 : 3.0));
    res = opU(res, vec2(wick, 4.0));
  }
  return res;
}
vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  if (m == 1.0){
    // Faint printed grid on the screen.
    vec3 q = p; q.xz = rot2(-0.18) * q.xz;
    vec2 g = abs(fract(q.xy * 4.0) - 0.5);
    float line = 1.0 - smoothstep(0.44, 0.48, max(g.x, g.y));
    return mix(base * 0.9, base, line);
  }
  return base;
}
`,
};
