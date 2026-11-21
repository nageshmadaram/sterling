import { VERTEX_SHADER, fragmentShader } from './prelude';
import type { ClayColor, ClaySceneDef } from './types';

/**
 * One shared WebGL2 context renders every Sterling Clay view: browsers cap
 * live contexts (~16), and a page can show several illustrations at once. Each
 * view owns a plain 2D canvas; the shared GL canvas is sized to the view,
 * drawn, and copied across in the same task.
 */
interface Program { program: WebGLProgram; uniforms: Record<string, WebGLUniformLocation | null> }
export interface ClayView {
  scene: ClaySceneDef;
  canvas: HTMLCanvasElement;
  /** Seconds offset so views of the same scene do not move in lock-step. */
  phase: number;
  /** Render only the still frame. */
  still: boolean;
  visible: boolean;
  drawn: boolean;
}

const UNIFORMS = ['uRes', 'uTime', 'uCamPos', 'uCamTarget', 'uFov', 'uFloor', 'uColor', 'uGloss', 'uGlow', 'uDark'];
const MAX_DPR = 2;
const FRAME_MS = 1000 / 30;

let gl: WebGL2RenderingContext | null | undefined;
let glCanvas: HTMLCanvasElement | null = null;
let quad: WebGLBuffer | null = null;
const programs = new Map<string, Program | null>();
const views = new Set<ClayView>();
let raf = 0;
let last = 0;
let start = 0;
let lost = false;

/** Whether this browser can render Clay scenes (WebGL2 with a working context). */
export function claySupported(): boolean {
  return !!context();
}

function context(): WebGL2RenderingContext | null {
  if (gl !== undefined) return lost ? null : gl;
  if (typeof document === 'undefined') { gl = null; return null; }
  try {
    glCanvas = document.createElement('canvas');
    gl = glCanvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, preserveDrawingBuffer: false, powerPreference: 'low-power' });
  } catch { gl = null; }
  // Test doubles and partial canvases can return an object without the WebGL2 API.
  if (!gl || !glCanvas || typeof gl.createShader !== 'function') { gl = null; return null; }
  glCanvas.addEventListener('webglcontextlost', event => { event.preventDefault(); lost = true; programs.clear(); notifyLost(); });
  glCanvas.addEventListener('webglcontextrestored', () => { lost = false; quad = null; for (const v of views) v.drawn = false; schedule(); });
  return gl;
}

const lostListeners = new Set<() => void>();
function notifyLost() { for (const fn of lostListeners) fn(); }
export function onClayContextLost(fn: () => void): () => void { lostListeners.add(fn); return () => lostListeners.delete(fn); }

function compile(g: WebGL2RenderingContext, type: number, source: string): WebGLShader | null {
  const shader = g.createShader(type);
  if (!shader) return null;
  g.shaderSource(shader, source);
  g.compileShader(shader);
  if (!g.getShaderParameter(shader, g.COMPILE_STATUS)) {
    console.warn('Sterling Clay shader failed:', g.getShaderInfoLog(shader));
    g.deleteShader(shader);
    return null;
  }
  return shader;
}

function programFor(scene: ClaySceneDef): Program | null {
  if (programs.has(scene.id)) return programs.get(scene.id)!;
  const g = context();
  if (!g) return null;
  const vs = compile(g, g.VERTEX_SHADER, VERTEX_SHADER);
  const fs = compile(g, g.FRAGMENT_SHADER, fragmentShader(scene.glsl, !!scene.customColor));
  let result: Program | null = null;
  if (vs && fs) {
    const program = g.createProgram()!;
    g.attachShader(program, vs);
    g.attachShader(program, fs);
    g.bindAttribLocation(program, 0, 'aPos');
    g.linkProgram(program);
    if (g.getProgramParameter(program, g.LINK_STATUS)) {
      const uniforms: Program['uniforms'] = {};
      for (const name of UNIFORMS) uniforms[name] = g.getUniformLocation(program, name);
      result = { program, uniforms };
    } else {
      console.warn('Sterling Clay link failed:', g.getProgramInfoLog(program));
      g.deleteProgram(program);
    }
  }
  if (vs) g.deleteShader(vs);
  if (fs) g.deleteShader(fs);
  programs.set(scene.id, result);
  return result;
}

/** Resolve a palette entry against the live design tokens, falling back to sane defaults. */
const ROLE_VARS: Record<string, [string, string]> = {
  accent: ['--sdl-accent', '#e8590c'],
  'accent-soft': ['--sdl-accent-subtle', '#fde3d3'],
  ok: ['--sdl-status-ok', '#1f9d55'],
  warn: ['--sdl-status-warn', '#d98a00'],
  critical: ['--sdl-status-critical', '#d23f31'],
  info: ['--sdl-status-info', '#2f6fde'],
  up: ['--sdl-market-up', '#1f9d55'],
  down: ['--sdl-market-down', '#d23f31'],
};
function parseColor(value: string): [number, number, number] | null {
  const v = value.trim();
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(v);
  if (hex) {
    const h = hex[1].length === 3 ? hex[1].split('').map(c => c + c).join('') : hex[1];
    return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255) as [number, number, number];
  }
  const rgb = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)/i.exec(v);
  if (rgb) return [rgb[1], rgb[2], rgb[3]].map(n => Number(n) / 255) as [number, number, number];
  return null;
}
// sRGB -> linear, so palettes authored as normal hex colours light correctly.
const linear = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
export function resolveColor(color: ClayColor, root: Element | null = typeof document !== 'undefined' ? document.documentElement : null): [number, number, number] {
  let source = color;
  const role = ROLE_VARS[color];
  if (role) {
    const live = root ? getComputedStyle(root).getPropertyValue(role[0]) : '';
    source = live && parseColor(live) ? live : role[1];
  }
  const rgb = parseColor(source) ?? [0.8, 0.8, 0.8];
  return rgb.map(linear) as [number, number, number];
}

function isDark(): boolean {
  if (typeof document === 'undefined') return false;
  const bg = parseColor(getComputedStyle(document.documentElement).getPropertyValue('--sdl-bg-canvas') || '');
  if (!bg) return false;
  return 0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2] < 0.4;
}

let paletteStamp = '';
let darkCache = false;
/** Theme changes re-resolve palettes on the next frame. */
function themeStamp(): string {
  if (typeof document === 'undefined') return '';
  const d = document.documentElement;
  return `${d.getAttribute('data-theme') ?? ''}|${d.getAttribute('data-appearance') ?? ''}|${d.className}`;
}

// Draws share one synchronous WebGL context. WebGL copies these uniform
// values on upload, so the next view can reuse the same staging arrays.
const colors = new Float32Array(36);
const gloss = new Float32Array(12);
const glow = new Float32Array(12);

/** Draw one frame of a scene at time `seconds` into `target` (2D canvas sized in device pixels). */
export function drawScene(scene: ClaySceneDef, target: HTMLCanvasElement, seconds: number): boolean {
  const g = context();
  if (!g || !glCanvas) return false;
  const prog = programFor(scene);
  if (!prog) return false;
  const w = target.width, h = target.height;
  if (!w || !h) return true;
  if (glCanvas.width !== w || glCanvas.height !== h) { glCanvas.width = w; glCanvas.height = h; }
  if (!quad) {
    quad = g.createBuffer();
    g.bindBuffer(g.ARRAY_BUFFER, quad);
    g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
  }
  g.bindBuffer(g.ARRAY_BUFFER, quad);
  g.enableVertexAttribArray(0);
  g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
  g.viewport(0, 0, w, h);
  g.clearColor(0, 0, 0, 0);
  g.clear(g.COLOR_BUFFER_BIT);
  g.useProgram(prog.program);
  const u = prog.uniforms;
  const cam = scene.camera ?? {};
  const loop = scene.loop ?? 6;
  g.uniform2f(u.uRes, w, h);
  g.uniform1f(u.uTime, ((seconds % loop) + loop) % loop);
  g.uniform3fv(u.uCamPos, cam.position ?? [0, 1.2, 6]);
  g.uniform3fv(u.uCamTarget, cam.target ?? [0, 0.3, 0]);
  g.uniform1f(u.uFov, cam.fov ?? 30);
  g.uniform1f(u.uFloor, scene.floor ?? -1);
  colors.fill(0);
  gloss.fill(0);
  glow.fill(0);
  for (let i = 0; i < Math.min(12, scene.materials.length); i++) {
    const mat = scene.materials[i];
    colors.set(resolveColor(mat.color), i * 3);
    gloss[i] = mat.gloss ?? 0.25;
    glow[i] = mat.glow ?? 0;
  }
  g.uniform3fv(u.uColor, colors);
  g.uniform1fv(u.uGloss, gloss);
  g.uniform1fv(u.uGlow, glow);
  g.uniform1f(u.uDark, darkCache ? 1 : 0);
  g.drawArrays(g.TRIANGLES, 0, 3);
  const ctx = target.getContext('2d');
  if (!ctx) return false;
  ctx.clearRect(0, 0, w, h);
  ctx.drawImage(glCanvas, 0, 0);
  return true;
}

function frame(now: number) {
  raf = 0;
  const stamp = themeStamp();
  if (stamp !== paletteStamp) { paletteStamp = stamp; darkCache = isDark(); for (const v of views) v.drawn = false; }
  const animate = now - last >= FRAME_MS;
  if (animate) last = now;
  let moving = false;
  for (const view of views) {
    if (!view.visible) continue;
    if (view.still) {
      if (!view.drawn) view.drawn = drawScene(view.scene, view.canvas, view.scene.still ?? 0.6);
      continue;
    }
    moving = true;
    if (animate || !view.drawn) view.drawn = drawScene(view.scene, view.canvas, (now - start) / 1000 + view.phase);
  }
  if (moving || [...views].some(v => v.visible && !v.drawn)) schedule();
}

function schedule() {
  if (raf || typeof requestAnimationFrame === 'undefined') return;
  if (typeof document !== 'undefined' && document.hidden) return;
  raf = requestAnimationFrame(frame);
}

if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', () => { if (!document.hidden) schedule(); });
}

export function addView(view: ClayView): () => void {
  if (!start) start = typeof performance !== 'undefined' ? performance.now() : 0;
  views.add(view);
  schedule();
  return () => { views.delete(view); };
}

export function refreshView(view: ClayView) { view.drawn = false; schedule(); }

/** Render a still to a PNG data URL (avatars, previews). */
export function renderStill(scene: ClaySceneDef, size: number, seconds = scene.still ?? 0.6): string | null {
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  if (!drawScene(scene, canvas, seconds)) return null;
  return canvas.toDataURL('image/png');
}

export const CLAY_MAX_DPR = MAX_DPR;
