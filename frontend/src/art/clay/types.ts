/**
 * Sterling Clay: original, in-house 3D illustrations rendered live in the
 * browser by signed-distance raymarching. No image, video or font assets, no
 * third-party art, no licence. Every scene is a few dozen lines of GLSL that
 * this repository owns outright.
 */
export type ClayWorkspace = 'kite' | 'radio' | 'tv' | 'shared';

/**
 * A palette colour: a hex value, or a theme role resolved from the live
 * design tokens so scenes follow the user's theme and accent.
 */
export type ClayColor = string | 'accent' | 'accent-soft' | 'ok' | 'warn' | 'critical' | 'info' | 'up' | 'down';

export interface ClayMaterial {
  color: ClayColor;
  /** 0 = chalky clay, 1 = polished. Default 0.25. */
  gloss?: number;
  /** 0..1 self-lit amount for screens, LEDs and flames. Default 0. */
  glow?: number;
}

export interface ClayCamera {
  /** Eye position. Default [0, 1.2, 6]. */
  position?: [number, number, number];
  /** Look-at point. Default [0, 0.3, 0]. */
  target?: [number, number, number];
  /** Vertical field of view in degrees. Default 30. */
  fov?: number;
}

export interface ClaySceneDef {
  id: string;
  workspace: ClayWorkspace;
  /** Short human title, shown to screen readers and in settings. */
  title: string;
  /**
   * GLSL ES 3.00 that defines exactly:
   *   vec2 sceneMap(vec3 p, float t)   // (signed distance, material index)
   * and may use every helper in the prelude (sdRoundBox, smin, rot2, ...).
   * Material indexes refer to `materials` below (0-based, max 12).
   * Optional: `vec3 sceneColor(float m, vec3 p, vec3 n, vec3 base, float t)`
   * when `customColor` is true, for printed details (grids, labels, stripes).
   */
  glsl: string;
  materials: ClayMaterial[];
  customColor?: boolean;
  camera?: ClayCamera;
  /** World-space y of the invisible floor that catches the soft shadow. Default -1. */
  floor?: number;
  /** Loop length in seconds; the time passed to the scene wraps at this. Default 6. */
  loop?: number;
  /** Time used for the still frame (reduced motion, avatars, previews). Default 0.6. */
  still?: number;
}
