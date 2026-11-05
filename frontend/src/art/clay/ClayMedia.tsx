import { useState } from 'react';
import { ClayView } from './ClayView';
import { claySupported } from './renderer';
import { clayScene } from './scenes';

/** Pre-rendered files made by scripts/clay-export.mjs from our own scenes. */
export const clayVideo = (id: string) => `/clay/${id}.webm`;
export const clayStill = (id: string) => `/clay/${id}-still.webp`;

/**
 * VP9 video with alpha plays transparently in Chromium and Firefox. Safari and
 * every iOS browser (all WebKit) would draw it on black.
 */
export function playsAlphaVideo(): boolean {
  if (typeof navigator === 'undefined' || typeof document === 'undefined') return false;
  const ua = navigator.userAgent || '';
  const ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const safari = /AppleWebKit/.test(ua) && !/Chrome|Chromium|Edg|Firefox|OPR/.test(ua);
  if (ios || safari) return false;
  try { return !!document.createElement('video').canPlayType('video/webm; codecs="vp9"'); } catch { return false; }
}

/**
 * One Sterling Clay animation, played the best way this browser can:
 * the pre-rendered transparent loop (Chromium, Firefox), the live 3D render
 * (Safari and anything else with WebGL2), or the still frame (reduced motion,
 * or nothing else available). Every path is Sterling's own art.
 */
export function ClayMedia({ id, still, className = '' }: { id: string; still?: boolean; className?: string }) {
  const [videoFailed, setVideoFailed] = useState(false);
  const scene = clayScene(id);
  const image = <img className={`${className} clay-still`} src={clayStill(id)} alt="" decoding="async" />;
  if (still) return image;
  if (!videoFailed && playsAlphaVideo()) {
    return <video className={className} src={clayVideo(id)} poster={clayStill(id)} autoPlay loop muted playsInline
      preload="auto" disablePictureInPicture onError={() => setVideoFailed(true)} />;
  }
  if (scene && claySupported()) return <ClayView scene={scene} className={className} fallback={image} />;
  return image;
}
