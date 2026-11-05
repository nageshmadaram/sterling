// Browser entry for scripts/clay-snapshot.mjs (not part of the app bundle).
import { CLAY_SCENES } from '../src/art/clay/scenes';
import { drawScene } from '../src/art/clay/renderer';

const w = window as unknown as Record<string, unknown>;
w.__render = (id: string, times: number[], size: number) => {
  const scene = CLAY_SCENES.find(s => s.id === id);
  if (!scene) return { error: 'unknown scene ' + id };
  const sheet = document.createElement('canvas');
  sheet.width = size * times.length; sheet.height = size;
  const ctx = sheet.getContext('2d')!;
  const one = document.createElement('canvas'); one.width = one.height = size;
  for (let i = 0; i < times.length; i++) {
    if (!drawScene(scene, one, times[i])) return { error: 'render failed (shader compile? see console)' };
    ctx.drawImage(one, i * size, 0);
  }
  return { png: sheet.toDataURL('image/png') };
};
w.__ids = () => CLAY_SCENES.map(s => s.id);

/** Every frame of one loop, as transparent PNG data URLs (for scripts/clay-export.mjs). */
w.__frames = (id: string, size: number, fps: number) => {
  const scene = CLAY_SCENES.find(s => s.id === id);
  if (!scene) return { error: 'unknown scene ' + id };
  const loop = scene.loop ?? 6;
  const count = Math.round(loop * fps);
  const one = document.createElement('canvas'); one.width = one.height = size;
  const frames: string[] = [];
  for (let i = 0; i < count; i++) {
    if (!drawScene(scene, one, (i / count) * loop)) return { error: 'render failed' };
    frames.push(one.toDataURL('image/png'));
  }
  if (!drawScene(scene, one, scene.still ?? 0.6)) return { error: 'render failed' };
  return { frames, still: one.toDataURL('image/png') };
};
