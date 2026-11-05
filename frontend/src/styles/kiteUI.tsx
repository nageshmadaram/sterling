import { CSSProperties } from 'react';
import { Glyph } from '../art/glyphs/Glyph';

/* ─────────────────────────────────────────────────────────────────────────
 * Kite UI tokens.
 *
 * These resolve through CSS variables (see ../styles/theme.ts) so the whole
 * terminal follows the light/dark switch without any component knowing a theme
 * exists. In light mode every one of them computes to the exact hex it used to
 * be hardcoded as, so this indirection changed nothing visible.
 *
 * Canvas and chart libraries cannot resolve a variable — they need
 * `readThemeHex()` instead.
 * ───────────────────────────────────────────────────────────────────────── */

export const k = {
  bg: 'var(--k-bg)',
  surface: 'var(--k-surface)',
  surfaceHover: 'var(--k-surface-hover)',
  border: 'var(--k-border)',
  text: 'var(--k-text)',
  dim: 'var(--k-dim)',
  blue: 'var(--k-blue)',
  red: 'var(--k-red)',
  green: 'var(--k-green)',
  amber: 'var(--k-amber)',
  orange: 'var(--k-orange)',
  cyan: 'var(--k-cyan)',
  purple: 'var(--k-purple)',
  fontFamily: 'var(--app-font, "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif)',
};

/* Translucent tint function */
export function tint(color: string, pct = 10): string {
  return `color-mix(in srgb, ${color} ${pct}%, transparent)`;
}

export const kStyles = {
  font: { fontFamily: k.fontFamily },
  pill: (color: string): CSSProperties => ({
    color,
    background: tint(color, 8),
    fontSize: '9px',
    padding: '2px 4px',
    borderRadius: '2px',
    fontWeight: 500,
    textTransform: 'uppercase',
  }),
};

// ─── Icons ──────────────────────────────────────────────────────────────────
// Sterling Glyphs (src/art/glyphs): original drawings, currentColor strokes.

const glyphIcon = (name: string, size = 14, weight?: number) => {
  const Icon = () => <Glyph name={name} size={size} weight={weight} />;
  Icon.displayName = `Icon(${name})`;
  return Icon;
};

export const Icons = {
  Depth: glyphIcon('depth'),
  Chart: glyphIcon('chart'),
  Trash: glyphIcon('trash'),
  More: glyphIcon('kebab'),
  Pin: glyphIcon('pin'),
  OptionChain: glyphIcon('option-chain'),
  Basket: glyphIcon('basket'),
  Bell: glyphIcon('bell'),
  Timer: glyphIcon('timer'),
  Search: glyphIcon('search'),
  ChevronUp: glyphIcon('chevron-up', 10, 2.5),
  ChevronDown: glyphIcon('chevron-down', 10, 2.5),
  Settings: glyphIcon('settings'),
  Filter: glyphIcon('filter'),
  Sliders: glyphIcon('sliders'),
  Info: glyphIcon('info'),
  ArrowUp: glyphIcon('arrow-up', 12),
  ArrowDown: glyphIcon('arrow-down', 12),
  Reload: glyphIcon('rotate'),
  Warning: glyphIcon('alert'),
  Pulse: glyphIcon('activity'),
  History: glyphIcon('history'),
};
