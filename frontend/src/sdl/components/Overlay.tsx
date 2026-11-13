import { useLayoutEffect, useId, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { IconButton } from './Button';
import './sdl.css';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import { Glyph } from '../../art/glyphs/Glyph';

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

function Overlay({ kind, open, onClose, title, children, actions, footer, wide, dismissOnScrim = true, initialFocus }: OverlayProps & { kind: 'dialog' | 'drawer' }) {
  const surface = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useModalLayer(open,surface,onClose);
  useMobileBackLayer(open,onClose,`sdl-${kind}`);
  useLayoutEffect(()=>{if(open){const first=initialFocus?.()||surface.current?.querySelector<HTMLElement>('.sdl-surface__body input:not(:disabled),.sdl-surface__body button:not(:disabled),.sdl-surface__body select:not(:disabled),.sdl-surface__body textarea:not(:disabled)');first?.focus({preventScroll:true});}},[open]);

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
              icon={<Glyph name="close" />} />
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
