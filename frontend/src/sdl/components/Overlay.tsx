import { useEffect, useId, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { IconButton } from './Button';
import './sdl.css';

/**
 * One overlay engine (spec §6):
 * - Dialog: a decision or short form. Centred on desktop.
 * - Drawer: a list you glance at while working (notifications, info). Right side on desktop.
 * Both become a bottom sheet with a grab handle on phones (CSS, ≤640px).
 * Pages are routes, and popovers/menus are anchored components, not overlays.
 */
export interface OverlayProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  /** Header actions placed before the close button. */
  actions?: ReactNode;
  footer?: ReactNode;
  /** Dialog widths: 480px (default) or 640px. */
  wide?: boolean;
  /** Close when the scrim is clicked. Off for forms that would lose input. */
  dismissOnScrim?: boolean;
  /** Element to focus first; defaults to the first focusable control in the body, then the close button. */
  initialFocus?: () => HTMLElement | null;
}

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
const stack: symbol[] = [];
let locks = 0;
let savedOverflow = '';

function Overlay({ kind, open, onClose, title, children, actions, footer, wide, dismissOnScrim = true, initialFocus }: OverlayProps & { kind: 'dialog' | 'drawer' }) {
  const surface = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    const token = Symbol('sdl-overlay');
    stack.push(token);
    const opener = document.activeElement as HTMLElement | null;
    if (locks++ === 0) { savedOverflow = document.body.style.overflow; document.body.style.overflow = 'hidden'; }
    const node = surface.current;
    const first = initialFocus?.() || node?.querySelector<HTMLElement>(FOCUSABLE.split(',').map(sel => `.sdl-surface__body ${sel}`).join(',')) || node?.querySelector<HTMLElement>(FOCUSABLE) || node;
    first?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (stack[stack.length - 1] !== token || !node) return; // only the topmost overlay reacts
      if (event.key === 'Escape') { event.stopPropagation(); closeRef.current(); return; }
      if (event.key !== 'Tab') return;
      const items = [...node.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(el => !el.closest('[hidden],[inert]'));
      if (!items.length) { event.preventDefault(); node.focus(); return; }
      const [head, tail] = [items[0], items[items.length - 1]];
      if (event.shiftKey && document.activeElement === head) { event.preventDefault(); tail.focus(); }
      else if (!event.shiftKey && document.activeElement === tail) { event.preventDefault(); head.focus(); }
    };
    document.addEventListener('keydown', onKey, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      stack.splice(stack.indexOf(token), 1);
      if (--locks === 0) document.body.style.overflow = savedOverflow;
      if (opener?.isConnected) opener.focus({ preventScroll: true });
    };
    // initialFocus is read once on open by design.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open || typeof document === 'undefined') return null;
  return createPortal(
    <div className={`sdl-scrim sdl-scrim--${kind}`} onMouseDown={event => { if (dismissOnScrim && event.target === event.currentTarget) onClose(); }}>
      <div ref={surface} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}
        className={`sdl-surface sdl-surface--${kind}${wide ? ' sdl-surface--wide' : ''}`}>
        <span className="sdl-surface__grab" aria-hidden="true" />
        <header className="sdl-surface__head">
          <h2 id={titleId} className="sdl-surface__title">{title}</h2>
          <div className="sdl-surface__actions">
            {actions}
            <IconButton label="Close" onClick={onClose}
              icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>} />
          </div>
        </header>
        <div className="sdl-surface__body">{children}</div>
        {footer && <footer className="sdl-surface__foot">{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}

export const Dialog = (props: OverlayProps) => <Overlay kind="dialog" {...props} />;
export const Drawer = (props: Omit<OverlayProps, 'wide'>) => <Overlay kind="drawer" {...props} />;
