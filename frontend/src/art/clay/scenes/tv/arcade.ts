import { CLAY } from '../../palette';
import type { ClaySceneDef } from '../../types';

/**
 * A chunky clay arcade cabinet: overhanging lit marquee, a glowing screen
 * with a tiny bat-and-ball game, and a control deck whose joystick waggles
 * while the buttons get tapped in turn.
 */
export const tvArcade: ClaySceneDef = {
  id: 'tv-arcade',
  workspace: 'tv',
  title: 'Arcade cabinet',
  loop: 6,
  still: 0.9,
  floor: -1.1,
  camera: { position: [1.4, 1.3, 5.9], target: [0, 0.02, 0], fov: 30 },
  customColor: true,
  materials: [
    { color: CLAY.violet, gloss: 0.3 },             // 0 cabinet (side stripes, kick plate)
    { color: CLAY.night, gloss: 0.5, glow: 0.85 },  // 1 screen (game drawn in sceneColor)
    { color: CLAY.lemon, gloss: 0.3, glow: 0.6 },   // 2 marquee (chase light)
    { color: CLAY.ink, gloss: 0.35 },               // 3 control deck, joystick shaft
    { color: CLAY.coral, gloss: 0.55 },             // 4 joystick ball
    { color: CLAY.mint, gloss: 0.5 },               // 5 buttons (tinted per button)
    { color: CLAY.slate, gloss: 0.3 },              // 6 coin door
    { color: CLAY.orange, gloss: 0.3, glow: 0.7 },  // 7 coin slots
  ],
  glsl: `
vec3 cabFrame(vec3 p){
  vec3 q = p;
  q.xz = rot2(0.45) * q.xz;
  return q;
}

// Control deck frame: sits at the foot of the screen bay, tipped toward the player.
vec3 deckFrame(vec3 q){
  vec3 d = q - vec3(0.0, -0.04, 0.52);
  d.yz = rot2(-0.2) * d.yz;
  return d;
}

vec2 sceneMap(vec3 p, float t){
  vec3 q = cabFrame(p);
  float a = t * TAU / 6.0;
  // Cabinet: a tall block, a forward hood for the marquee, and a screen bay cut in.
  float body = sdRoundBox(q - vec3(0.0, 0.0, 0.0), vec3(0.55, 1.1, 0.4), 0.12);
  float hood = sdRoundBox(q - vec3(0.0, 0.98, 0.12), vec3(0.55, 0.22, 0.46), 0.1);
  body = smin(body, hood, 0.04);
  float bay = sdRoundBox(q - vec3(0.0, 0.4, 0.62), vec3(0.42, 0.38, 0.44), 0.08);
  body = smax(body, -bay, 0.05);
  vec2 res = vec2(body, 0.0);
  // Screen, leaning back a touch inside the bay.
  vec3 s = q - vec3(0.0, 0.42, 0.22);
  s.yz = rot2(0.12) * s.yz;
  res = opU(res, vec2(sdPanel(s, vec2(0.36, 0.31), 0.03, 0.07), 1.0));
  // Marquee light on the hood front.
  res = opU(res, vec2(sdPanel(q - vec3(0.0, 0.98, 0.58), vec2(0.45, 0.14), 0.025, 0.07), 2.0));
  // Coin door with two glowing slots.
  vec3 cd = q - vec3(0.0, -0.55, 0.41);
  res = opU(res, vec2(sdPanel(cd, vec2(0.2, 0.24), 0.03, 0.06), 6.0));
  vec3 cs = vec3(abs(cd.x) - 0.08, cd.y - 0.08, cd.z - 0.03);
  res = opU(res, vec2(sdCapsule(cs, vec3(0.0, -0.05, 0.0), vec3(0.0, 0.05, 0.0), 0.022), 7.0));
  // Control deck.
  vec3 d = deckFrame(q);
  res = opU(res, vec2(sdRoundBox(d, vec3(0.57, 0.07, 0.24), 0.06), 3.0));
  if (length(d - vec3(0.0, 0.2, 0.0)) - 0.75 < res.x){
    // Joystick: shaft waggles on a slow circle, ball on top.
    vec3 j = d - vec3(-0.27, 0.07, 0.02);
    vec2 tilt = vec2(0.42 * sin(a), 0.22 * sin(2.0 * a));
    vec3 tip = vec3(sin(tilt.x), 1.0, sin(tilt.y)) * 0.24;
    res = opU(res, vec2(sdCylinder(j, 0.07, 0.02, 0.015), 3.0));
    res = opU(res, vec2(sdCapsule(j, vec3(0.0), tip, 0.028), 3.0));
    res = opU(res, vec2(sdSphere(j - tip, 0.085), 4.0));
    // Three buttons, each tapped in turn.
    for (int i = 0; i < 3; i++){
      float fi = float(i);
      float press = pow(saturate(sin(a * 2.0 - fi * 1.4)), 10.0);
      vec3 b = d - vec3(0.02 + fi * 0.17, 0.085 - 0.035 * press, -0.03 + 0.05 * mod(fi, 2.0));
      res = opU(res, vec2(sdCylinder(b, 0.072, 0.045, 0.028), 5.0));
    }
  }
  return res;
}

vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t){
  vec3 q = cabFrame(p);
  float a = t * TAU / 6.0;
  if (m == 1.0){
    // Tiny game: a row of bricks, a bat sliding along the bottom, a bouncing ball.
    vec3 s = q - vec3(0.0, 0.42, 0.22);
    s.yz = rot2(0.12) * s.yz;
    vec2 u = s.xy;
    vec3 col = mix(base, vec3(0.31, 0.45, 0.85), 0.4 - 0.5 * length(u));
    vec2 bc = vec2(fract(u.x / 0.16 + 0.5) - 0.5, u.y - 0.19);
    float brick = step(abs(bc.x), 0.4) * step(abs(bc.y), 0.035) * step(abs(u.x), 0.3);
    float row = floor(u.x / 0.16 + 0.5);
    vec3 brickCol = mod(row, 2.0) < 0.5 ? vec3(0.95, 0.55, 0.5) : vec3(0.97, 0.84, 0.45);
    col = mix(col, brickCol, brick);
    float batX = 0.17 * sin(a);
    float bat = step(abs(u.x - batX), 0.08) * step(abs(u.y + 0.22), 0.022);
    col = mix(col, vec3(0.56, 0.83, 0.71), bat);
    vec2 ball = vec2(0.2 * sin(a), -0.19 + 0.3 * abs(sin(a * 1.5)));
    col = mix(col, vec3(1.0), 1.0 - smoothstep(0.03, 0.04, length(u - ball)));
    // Scanlines.
    col *= 0.9 + 0.1 * step(0.5, fract(u.y * 40.0));
    return col;
  }
  if (m == 0.0){
    // Two side stripes and a darker kick plate along the bottom.
    float side = smoothstep(0.6, 0.8, abs(n.x));
    float k = q.y + 0.55 * q.z;
    float st = (1.0 - smoothstep(0.07, 0.09, abs(k + 0.05))) + (1.0 - smoothstep(0.03, 0.05, abs(k - 0.17)));
    vec3 col = mix(base, vec3(0.97, 0.84, 0.45), saturate(st) * side);
    return mix(col, base * 0.6, 1.0 - smoothstep(-0.96, -0.94, q.y));
  }
  if (m == 2.0){
    // A soft highlight sweeps across the marquee twice per loop.
    float sweep = -0.8 + 1.6 * fract(t / 3.0);
    float shine = exp(-pow((q.x - sweep) / 0.13, 2.0));
    return mix(base * 0.88, vec3(1.0, 0.98, 0.9), shine * 0.8);
  }
  if (m == 5.0){
    // Tint each button by its position along the deck.
    vec3 d = q - vec3(0.0, -0.04, 0.52);
    float i = floor((d.x - 0.02) / 0.17 + 0.5);
    return i < 0.5 ? base : (i < 1.5 ? vec3(0.56, 0.77, 0.94) : vec3(0.95, 0.65, 0.78));
  }
  return base;
}
`,
};
