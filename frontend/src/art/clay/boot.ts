/**
 * Startup-screen art. index.html's inline script picks the scene and shows the
 * pre-rendered loop or, on WebKit, the still frame marked with data-scene;
 * this module upgrades that still to the live 3D render when WebGL2 exists,
 * until the workspace is ready. Loaded before the app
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
  const stillImage = art.querySelector<HTMLImageElement>('img.boot-still');
  const remove = addView({ scene, canvas, phase: 0, still: false, visible: true, drawn: false });
  stillImage?.remove();
  // The curtain hides when the workspace is ready; stop drawing then.
  window.addEventListener('sterling-startup-ready', () => { remove(); }, { once: true });
}

mountBootScene();
