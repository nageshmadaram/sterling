import type { CSSProperties } from 'react';
import { HALLMARK_THEMES, type ThemePreset } from '../appearance/catalog';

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
  return <details className="hallmark-tree hallmark-level" data-level="brand" defaultOpen={active}>
    <summary><span>◈ Hallmark</span><span className="hallmark-menu-count">{HALLMARK_THEMES.length} themes ›</span></summary>
    <div className="hallmark-submenu" role="group" aria-label="Hallmark theme modes">
      {([false, true] as const).map(dark => {
        const themes = HALLMARK_THEMES.filter(theme => theme.dark === dark);
        const categories = [...new Set(themes.map(theme => theme.category))].sort();
        const name = dark ? 'Dark' : 'Light';
        return <details key={name} className="hallmark-level" defaultOpen={themes.some(theme => theme.id === selectedId)}>
          <summary><span>{dark ? '☾' : '☀'} {name}</span><span className="hallmark-menu-count">{themes.length} ›</span></summary>
          <div className="hallmark-submenu" role="group" aria-label={`Hallmark ${name.toLowerCase()} categories`}>
            {categories.map(category => {
              const members = themes.filter(theme => theme.category === category);
              return <details key={category} className="hallmark-level" defaultOpen={members.some(theme => theme.id === selectedId)}>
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
              </details>;
            })}
          </div>
        </details>;
      })}
    </div>
  </details>;
}
