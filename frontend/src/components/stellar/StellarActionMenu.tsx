import {useLayoutEffect, useRef, useState, type RefObject} from 'react';
import {createPortal} from 'react-dom';
import {Glyph} from '../../art/glyphs/Glyph';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useStudioSurface} from '../../studio/useStudioSurface';

export type StellarMenuAction = {id: string; label: string; icon: string; onSelect: () => void; disabled?: boolean; separatorBefore?: boolean};
const focusable = 'button:not(:disabled),a[href],input:not(:disabled):not([type=hidden]),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]';
function visible(node: HTMLElement) {
  if (node.closest('[hidden],[inert]') || node.tabIndex < 0) return false;
  for (let element: HTMLElement | null = node; element; element = element.parentElement) {
    const style = getComputedStyle(element);
    if (style.display === 'none' || style.visibility === 'hidden') return false;
  }
  return true;
}

/** Owns presentation and focus only. Every action remains with its domain owner. */
export function StellarActionMenu({id, label, anchorRef, actions, onClose, initialFocus = 'first'}: {
  id: string; label: string; anchorRef: RefObject<HTMLButtonElement | null>;
  actions: readonly StellarMenuAction[]; onClose: () => void; initialFocus?: 'first' | 'last';
}) {
  const surface=useStudioSurface();
  const panel = useRef<HTMLDivElement>(null);
  const close = useRef(onClose); close.current = onClose;
  const closing = useRef(false);
  const restoreFocus = useRef(true);
  const placement = useRef<(() => void) | null>(null);
  const [position, setPosition] = useState<{top: number; left: number; maxHeight: number; maxWidth: number} | null>(null);
  const positioned = position !== null;
  const dismiss = (restore = true) => {if (closing.current) return; closing.current=true; restoreFocus.current = restore; close.current();};
  useMobileBackLayer(true, () => dismiss(), 'stellar-actions');

  useLayoutEffect(() => {
    const anchor = anchorRef.current;
    const menu = panel.current;
    if (!anchor || !menu) return;
    let disposed = false;
    const place = () => {
      if (disposed) return;
      if (!anchor.isConnected || !visible(anchor)) {dismiss(false); return;}
      const viewport = window.visualViewport;
      const width = viewport?.width || window.innerWidth;
      const height = viewport?.height || window.innerHeight;
      const y = viewport?.offsetTop || 0;
      const x = viewport?.offsetLeft || 0;
      const rect = anchor.getBoundingClientRect();
      if (rect.bottom < y || rect.top > y + height || rect.right < x || rect.left > x + width) {dismiss(false); return;}
      const bounds = menu.getBoundingClientRect();
      const menuWidth = Math.min(bounds.width || 230, width - 16);
      const menuHeight = Math.min(bounds.height, height - 16);
      const below = y + height - rect.bottom - 6;
      const above = rect.top - y - 6;
      const preferredTop = below < menuHeight && above > below ? rect.top - menuHeight - 6 : rect.bottom + 6;
      const top = Math.max(y + 8, Math.min(preferredTop, y + height - menuHeight - 8));
      const left = Math.max(x + 8, Math.min(rect.right - menuWidth, x + width - menuWidth - 8));
      const maxHeight = Math.max(0,height - 16), maxWidth = Math.max(0,width - 16);
      setPosition(current => current?.top === top && current.left === left && current.maxHeight === maxHeight && current.maxWidth === maxWidth ? current : {top,left,maxHeight,maxWidth});
    };
    placement.current = place;
    place();
    const pointer = (event: PointerEvent) => {
      if (event.target instanceof Node && !menu.contains(event.target) && !anchor.contains(event.target)) dismiss(false);
    };
    const focus = (event: FocusEvent) => {
      if (event.target instanceof Node && !menu.contains(event.target) && !anchor.contains(event.target)) dismiss(false);
    };
    const scroll = (event: Event) => {if (!(event.target instanceof Node) || !menu.contains(event.target)) place();};
    const home = () => dismiss(false);
    document.addEventListener('pointerdown', pointer, true);
    document.addEventListener('focusin', focus);
    window.addEventListener('scroll', scroll, true);
    window.addEventListener('resize', place);
    window.addEventListener('sterling-home', home);
    window.visualViewport?.addEventListener('resize', place);
    window.visualViewport?.addEventListener('scroll', place);
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(place);
    observer?.observe(menu);
    return () => {
      disposed = true;
      document.removeEventListener('pointerdown', pointer, true);
      document.removeEventListener('focusin', focus);
      window.removeEventListener('scroll', scroll, true);
      window.removeEventListener('resize', place);
      window.removeEventListener('sterling-home', home);
      window.visualViewport?.removeEventListener('resize', place);
      window.visualViewport?.removeEventListener('scroll', place);
      observer?.disconnect();
      placement.current = null;
      if (restoreFocus.current && anchor.isConnected && !anchor.closest('[inert]') && (menu.contains(document.activeElement) || document.activeElement === document.body)) anchor.focus({preventScroll:true});
    };
  }, [anchorRef, initialFocus]);

  // Focus after the measured placement is committed; browsers cannot focus a
  // visibility:hidden element. Data refreshes may reposition without resetting it.
  useLayoutEffect(() => {
    if (!positioned) return;
    const items = panel.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)');
    items?.[initialFocus === 'last' ? items.length - 1 : 0]?.focus({preventScroll:true});
  }, [positioned, initialFocus]);
  useLayoutEffect(() => {placement.current?.();});

  return createPortal(<div {...surface} id={id} ref={panel} className="st-action-menu" role="menu" aria-label={label}
    style={{top:position?.top || 0,left:position?.left || 0,maxHeight:position?.maxHeight,maxWidth:position?.maxWidth,visibility:position ? 'visible' : 'hidden'}}
    onKeyDown={event => {
      const items = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)')];
      if (['ArrowDown','ArrowUp','Home','End'].includes(event.key)) {
        event.preventDefault();
        const current = items.indexOf(document.activeElement as HTMLButtonElement);
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (current + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
        items[next]?.focus({preventScroll:true});
      } else if (event.key === 'Escape') {
        event.preventDefault();event.stopPropagation();dismiss();
      } else if (event.key === 'Tab') {
        event.preventDefault();
        const outside = [...document.querySelectorAll<HTMLElement>(focusable)].filter(node => !panel.current?.contains(node) && visible(node));
        const index = outside.indexOf(anchorRef.current!);
        const next = index + (event.shiftKey ? -1 : 1);
        dismiss(false);
        outside[(next + outside.length) % outside.length]?.focus({preventScroll:true});
      }
    }}>
    {actions.map(action => <button type="button" role="menuitem" tabIndex={-1} key={action.id} disabled={action.disabled}
      data-separator={action.separatorBefore || undefined} onClick={event => {
        event.stopPropagation();
        anchorRef.current?.focus({preventScroll:true});
        dismiss(false);
        action.onSelect();
      }}><Glyph name={action.icon} size={15}/><span>{action.label}</span></button>)}
  </div>, document.body);
}
