import { useRef, type HTMLAttributes, type ReactNode } from 'react';
import { IconButton } from './Button';
import { Glyph } from '../../art/glyphs/Glyph';

export type ToastTone = 'neutral' | 'info' | 'success' | 'warning' | 'critical';

export interface ToastProps extends Omit<HTMLAttributes<HTMLDivElement>, 'title'> {
  tone?: ToastTone;
  title: ReactNode;
  /** What happened and what it means, in one or two short sentences. */
  children?: ReactNode;
  /** Quiet trailing line: a time, an ID. */
  meta?: ReactNode;
  /** Up to two Buttons (tertiary/secondary, compact). */
  actions?: ReactNode;
  /** Shows the close button and enables swipe-to-dismiss. */
  onDismiss?: () => void;
  dismissLabel?: string;
  /** Replaces the tone icon (e.g. a live pulse). */
  icon?: ReactNode;
}

const TONE_GLYPHS: Record<ToastTone, string> = {
  neutral: 'alert-circle',
  info: 'info',
  success: 'check-circle',
  warning: 'alert',
  critical: 'x-circle',
};

export function ToneIcon({ tone }: { tone: ToastTone }) {
  return <Glyph name={TONE_GLYPHS[tone]} weight={1.8} />;
}

const CLOSE = <Glyph name="close" weight={1.8} />;

/**
 * The one notification card: tone icon, sentence-case title, body, actions,
 * meta. Critical and warning toasts announce as alerts; the rest as status.
 */
export function Toast({ tone = 'neutral', title, children, meta, actions, onDismiss, dismissLabel = 'Dismiss notification',
  icon, className, role, ...rest }: ToastProps) {
  const gesture = useRef<{ x: number; y: number } | null>(null);
  return (
    <div {...rest} className={['sdl-toast', `sdl-toast--${tone}`, className].filter(Boolean).join(' ')}
      role={role ?? (tone === 'critical' ? 'alert' : 'status')} aria-atomic="true"
      onPointerDown={event => {
        rest.onPointerDown?.(event);
        if (!onDismiss || (event.target as HTMLElement).closest('button,a')) return;
        gesture.current = { x: event.clientX, y: event.clientY };
      }}
      onPointerUp={event => {
        rest.onPointerUp?.(event);
        const start = gesture.current; gesture.current = null;
        const dx = start ? event.clientX - start.x : 0;
        if (onDismiss && start && Math.abs(dx) >= 50 && Math.abs(dx) > Math.abs(event.clientY - start.y)) onDismiss();
      }}
      onPointerCancel={() => { gesture.current = null; }}>
      <span className="sdl-toast__icon">{icon ?? <ToneIcon tone={tone} />}</span>
      <div className="sdl-toast__body">
        <div className="sdl-toast__title">{title}</div>
        {children && <div className="sdl-toast__text">{children}</div>}
        {(actions || meta) && <div className="sdl-toast__foot">
          {actions}
          {meta && <span className="sdl-toast__meta">{meta}</span>}
        </div>}
      </div>
      {onDismiss && <IconButton className="sdl-toast__close" size="compact" label={dismissLabel} icon={CLOSE} onClick={onDismiss} />}
    </div>
  );
}

/** Fixed stack for toasts. Desktop: bottom-right. Phone: above the tab bar. */
export function ToastStack({ children, label, placement = 'end', className, ...rest }:
  HTMLAttributes<HTMLDivElement> & { label: string; placement?: 'end' | 'top' }) {
  return <div {...rest} role="region" aria-label={label}
    className={['sdl-toast-stack', `sdl-toast-stack--${placement}`, className].filter(Boolean).join(' ')}>{children}</div>;
}
