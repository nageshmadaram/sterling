import { useRef, type HTMLAttributes, type ReactNode } from 'react';
import { IconButton } from './Button';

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

const PATHS: Record<ToastTone, string> = {
  neutral: 'M12 8v4M12 16h.01M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
  info: 'M12 11v5M12 8h.01M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
  success: 'M8 12.5l2.5 2.5L16 9.5M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
  warning: 'M12 9v4M12 17h.01M10.3 4.2L2.6 18a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z',
  critical: 'M15 9l-6 6M9 9l6 6M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
};

export function ToneIcon({ tone }: { tone: ToastTone }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true"><path d={PATHS[tone]} /></svg>;
}

const CLOSE = <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>;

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
