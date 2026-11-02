import { Children, cloneElement, isValidElement, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { layoutViewport, toLayoutPx } from '../styles/applyViewportScale';
import { HALLMARK_THEMES, type ThemePreset } from '../appearance/catalog';

function Disclosure({initialOpen, className, children}: {initialOpen: boolean; className: string; children: ReactNode}) {
  const [open, setOpen] = useState(initialOpen);
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => setOpen(initialOpen), [initialOpen]);
  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const node = ref.current;
      if (!node) return;
      // On reopening, descendants mount before their ancestors' layout effects.
      // Position the entire ancestor chain first so every anchor is current.
      const position = (node:HTMLDetailsElement) => {
        const parent = node.parentElement?.closest('details');
        if (parent instanceof HTMLDetailsElement) position(parent);
        const panel = node.querySelector<HTMLElement>(':scope > .hallmark-submenu');
        if (!panel) return;
        panel.style.removeProperty('left');
        panel.style.removeProperty('top');
        if (!node.closest('.sterling-theme-menu') || !window.matchMedia?.('(min-width: 1180px)').matches) return;
        const rect = node.getBoundingClientRect();
        const anchor = {left: toLayoutPx(rect.left), right: toLayoutPx(rect.right), top: toLayoutPx(rect.top)};
        const viewport = layoutViewport();
        const width = Math.min(228, viewport.width - 24);
        const left = anchor.left - width - 4 >= 12 ? anchor.left - width - 4 : Math.min(anchor.right + 4, viewport.width - width - 12);
        panel.style.left = `${left}px`;
        panel.style.top = `${Math.max(12, Math.min(anchor.top, viewport.height - panel.offsetHeight - 12))}px`;
      };
      position(node);
    };
    place();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => { window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true); };
  }, [open]);
  return <details ref={ref} className={className} open={open} onToggle={event=>{
    if(event.target === event.currentTarget) {
      const node = event.currentTarget;
      setOpen(node.open);
      if (node.open) for (const sibling of Array.from(node.parentElement?.children ?? [])) {
        if (sibling !== node && sibling instanceof HTMLDetailsElement) sibling.open = false;
      }
    }
  }} onKeyDown={event=>{
    const target = event.target as HTMLElement;
    // Each disclosure owns only its immediate summary and options.
    if (target.closest('details') !== event.currentTarget) return;
    const node = event.currentTarget;
    const summary = node.querySelector<HTMLElement>(':scope > summary');
    if (event.key === 'ArrowRight' && target === summary) {
      event.preventDefault(); event.stopPropagation(); setOpen(true);
      requestAnimationFrame(() => node.querySelector<HTMLElement>(':scope > .hallmark-submenu > details > summary, :scope > .hallmark-submenu > button')?.focus());
    } else if (event.key === 'ArrowLeft' || event.key === 'Escape') {
      const parent = node.parentElement?.closest('details');
      if (open || parent) {
        event.preventDefault(); event.stopPropagation();
        if (open) { setOpen(false); summary?.focus(); }
        else if (parent) { parent.open = false; parent.querySelector('summary')?.focus(); }
      }
    } else if (['ArrowDown','ArrowUp','Home','End'].includes(event.key)) {
      event.preventDefault(); event.stopPropagation();
      const group = target === summary ? node.parentElement : target.parentElement;
      const items = Array.from(group?.children ?? []).flatMap(child => child instanceof HTMLDetailsElement ? [child.querySelector<HTMLElement>(':scope > summary')!] : child instanceof HTMLButtonElement ? [child] : []).filter(Boolean);
      const index = items.indexOf(target);
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
      items[next]?.focus();
    }
  }}>{Children.map(children, child => isValidElement<{'aria-hidden'?: boolean; inert?: boolean}>(child) && child.type === 'div'
    ? cloneElement(child, {'aria-hidden': !open, inert: !open}) : child)}</details>;
}

/**
 * Native disclosure hierarchy: Hallmark -> Light/Dark -> Category -> Theme.
 * Works by pointer, touch and keyboard without hover-dependent navigation.
 * The list is shared by the KITE dropdown and global account menu.
 */
export function HallmarkThemeMenu({
  selectedId,
  onChoose,
}: {
  selectedId: string;
  onChoose: (theme: ThemePreset) => void;
}) {
  const active = selectedId.startsWith('hallmark-');
  return <Disclosure className="hallmark-tree hallmark-level" initialOpen={active}>
    <summary><span>◈ Hallmark</span><span className="hallmark-menu-count">{HALLMARK_THEMES.length} themes ›</span></summary>
    <div className="hallmark-submenu" role="group" aria-label="Hallmark theme modes">
      {([false, true] as const).map(dark => {
        const themes = HALLMARK_THEMES.filter(theme => theme.dark === dark);
        const categories = [...new Set(themes.map(theme => theme.category))].sort();
        const name = dark ? 'Dark' : 'Light';
        return <Disclosure key={name} className="hallmark-level" initialOpen={themes.some(theme => theme.id === selectedId)}>
          <summary><span>{dark ? '☾' : '☀'} {name}</span><span className="hallmark-menu-count">{themes.length} ›</span></summary>
          <div className="hallmark-submenu" role="group" aria-label={`Hallmark ${name.toLowerCase()} categories`}>
            {categories.map(category => {
              const members = themes.filter(theme => theme.category === category);
              return <Disclosure key={category} className="hallmark-level" initialOpen={members.some(theme => theme.id === selectedId)}>
                <summary><span>{category}</span><span className="hallmark-menu-count">{members.length} ›</span></summary>
                <div className="hallmark-submenu hallmark-theme-list" role="group" aria-label={`${name} ${category} themes`}>
                  {members.map(theme => <button key={theme.id} type="button"
                    role="menuitemradio" aria-checked={selectedId === theme.id}
                    className="hallmark-theme-option" onClick={() => onChoose(theme)}>
                    <span className="hallmark-theme-swatch" style={{ '--swatch': theme.accent, background: theme.surface, borderColor: theme.border } as CSSProperties} aria-hidden="true" />
                    <span>{theme.name}</span>
                    {selectedId === theme.id && <span className="hallmark-theme-selected" aria-hidden="true">✓</span>}
                  </button>)}
                </div>
              </Disclosure>;
            })}
          </div>
        </Disclosure>;
      })}
    </div>
  </Disclosure>;
}
