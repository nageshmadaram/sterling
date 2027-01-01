import { useRef, useState, type CSSProperties, type PointerEvent } from 'react';

const DISMISS_PX = 68;

/**
 * Mobile notification swipe-to-dismiss hook.
 * Supports swiping left, right, or up (ignores downward pulls and taps on buttons).
 */
export function useSwipeDismiss(onDismiss: (() => void) | undefined) {
  const startRef = useRef<{ x: number; y: number; id: number } | null>(null);
  const [offset, setOffset] = useState<{ x: number; y: number; dragging: boolean }>({
    x: 0,
    y: 0,
    dragging: false,
  });

  if (!onDismiss) {
    return {
      style: undefined as CSSProperties | undefined,
      handlers: {},
    };
  }

  const onPointerDown = (ev: PointerEvent<HTMLElement>) => {
    const target = ev.target as HTMLElement | null;
    if (target?.closest('button, a, input, select, textarea')) return;
    startRef.current = { x: ev.clientX, y: ev.clientY, id: ev.pointerId };
    ev.currentTarget.setPointerCapture?.(ev.pointerId);
    setOffset({ x: 0, y: 0, dragging: true });
  };

  const onPointerMove = (ev: PointerEvent<HTMLElement>) => {
    const start = startRef.current;
    if (!start || start.id !== ev.pointerId) return;
    const dx = ev.clientX - start.x;
    const dy = ev.clientY - start.y;
    // Allow left, right, or upward swipe; damp downward drag so it feels anchored.
    const clampedY = dy < 0 ? dy : dy * 0.12;
    setOffset({ x: dx, y: clampedY, dragging: true });
  };

  const finish = (ev: PointerEvent<HTMLElement>) => {
    const start = startRef.current;
    if (!start || start.id !== ev.pointerId) return;
    startRef.current = null;
    const dx = ev.clientX - start.x;
    const dy = ev.clientY - start.y;
    if (Math.abs(dx) >= DISMISS_PX || dy <= -DISMISS_PX * 0.7) {
      setOffset({ x: dx, y: dy, dragging: false });
      onDismiss();
      return;
    }
    setOffset({ x: 0, y: 0, dragging: false });
  };

  const travel = Math.max(Math.abs(offset.x), Math.max(0, -offset.y));
  const opacity = offset.dragging ? Math.max(0.28, 1 - travel / 190) : 1;

  const style: CSSProperties = {
    transform: offset.x || offset.y ? `translate3d(${offset.x}px, ${offset.y}px, 0)` : undefined,
    opacity,
    transition: offset.dragging ? 'none' : 'transform 180ms ease, opacity 180ms ease',
    touchAction: 'pan-y',
    userSelect: offset.dragging ? 'none' : undefined,
  };

  return {
    style,
    handlers: {
      onPointerDown,
      onPointerMove,
      onPointerUp: finish,
      onPointerCancel: finish,
    },
  };
}
