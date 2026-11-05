/**
 * Startup-screen art. index.html's inline script picks the scene (same rules
 * as the in-app loader) and marks #sterling-boot-art with data-scene; this
 * module draws it live until the workspace is ready. Loaded before the app
 * bundle and sharing its renderer, so there is still only one GL context.
 */
import { clayScene } from './scenes';
import { addView, claySupported, CLAY_MAX_DPR } from './renderer';

function mountBootScene() {
  const art = document.getElementById('sterling-boot-art');
  const id = art?.getAttribute('data-scene');
  if (!art || !id || document.documentElement.getAttribute('data-startup') === 'ready') return;
  const scene = clayScene(id);
  if (!scene || !claySupported()) return;
  const canvas = document.createElement('canvas');
  canvas.className = 'boot-media';
  canvas.setAttribute('aria-hidden', 'true');
  const size = art.clientWidth || 168;
  canvas.width = canvas.height = Math.round(size * Math.min(CLAY_MAX_DPR, window.devicePixelRatio || 1));
  art.appendChild(canvas);
  const remove = addView({ scene, canvas, phase: 0, still: art.hasAttribute('data-still'), visible: true, drawn: false });
  // The curtain hides when the workspace is ready; stop drawing then.
  window.addEventListener('sterling-startup-ready', () => { remove(); canvas.remove(); }, { once: true });
}

mountBootScene();
