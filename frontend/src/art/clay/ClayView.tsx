import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { addView, claySupported, onClayContextLost, refreshView, CLAY_MAX_DPR, type ClayView as View } from './renderer';
import type { ClaySceneDef } from './types';

export interface ClayViewProps {
  scene: ClaySceneDef;
  /** CSS pixel size of the square view. Omit to fill the parent box (measured). */
  size?: number;
  /** Render one still frame instead of animating. */
  still?: boolean;
  /** Shown when WebGL2 is unavailable or the GPU context is lost. */
  fallback?: ReactNode;
  className?: string;
  style?: CSSProperties;
  /** Accessible name; omit for decorative use (then aria-hidden). */
  label?: string;
}

const reducedMotion = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
let phaseSeed = 0;

/** A live Sterling Clay illustration. Pauses offscreen and in hidden tabs. */
export function ClayView({ scene, size, still, fallback = null, className, style, label }: ClayViewProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [failed, setFailed] = useState(() => !claySupported());
  const [measured, setMeasured] = useState(0);
  const motionOff = !!still || reducedMotion() || (typeof document !== 'undefined' && document.documentElement.dataset.appearanceMotion === 'off');
  const px = size ?? measured;

  useEffect(() => onClayContextLost(() => setFailed(true)), []);
  useEffect(() => {
    if (size !== undefined || failed) return undefined;
    const el = canvas.current;
    if (!el || typeof ResizeObserver === 'undefined') { setMeasured(120); return undefined; }
    const observer = new ResizeObserver(([entry]) => setMeasured(Math.round(Math.min(entry.contentRect.width, entry.contentRect.height || entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, [size, failed]);
  useEffect(() => {
    const el = canvas.current;
    if (!el || failed || !px) return undefined;
    const dpr = Math.min(CLAY_MAX_DPR, typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1);
    el.width = el.height = Math.round(px * dpr);
    const view: View = { scene, canvas: el, phase: (phaseSeed++ % 7) * 0.37, still: motionOff, visible: true, drawn: false };
    const remove = addView(view);
    let observer: IntersectionObserver | undefined;
    if (typeof IntersectionObserver !== 'undefined') {
      observer = new IntersectionObserver(entries => {
        view.visible = entries.some(entry => entry.isIntersecting);
        if (view.visible) refreshView(view);
      });
      observer.observe(el);
    }
    return () => { observer?.disconnect(); remove(); };
  }, [scene, px, motionOff, failed]);

  if (failed) return <>{fallback}</>;
  const box: CSSProperties = size !== undefined ? { width: size, height: size } : { width: '100%', height: '100%' };
  return <canvas ref={canvas} className={className} data-clay-scene={scene.id}
    style={{ display: 'block', ...box, ...style }}
    role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true} />;
}
