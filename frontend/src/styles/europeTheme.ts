import { THEME_TOKENS } from './theme';

const LIGHT_KITE_COLORS = new Map(THEME_TOKENS.map(([name, light]) => [name, light]));
const lightKiteColor = (name: string): string => {
  const value = LIGHT_KITE_COLORS.get(name);
  if (!value) throw new Error(`Unknown canonical KITE token: ${name}`);
  return value;
};

/**
 * KITE-only Europe theme tokens.
 *
 * The selector includes both workspace and appearance so Radio/Echo, TV/Space,
 * administration, and existing light/dark/grey themes are unaffected.
 */
export const EUROPE_TOKENS = {
  'bg-base': '#f4f6f8',
  'bg-elevated': '#ffffff',
  'bg-subtle': '#edf1f5',
  'bg-card': '#ffffff',
  'bg-panel': '#fbfcfe',
  'bg-overlay': 'rgba(23, 33, 47, 0.46)',
  'bg-floating': '#ffffff',
  'text-primary': '#17212f',
  'text-secondary': '#425064',
  'text-tertiary': '#596779',
  'text-muted': '#586579',
  'text-disabled': '#6b7785',
  'text-inverse': '#ffffff',
  'border-subtle': '#e2e8ef',
  'border-default': '#cbd5e1',
  'border-strong': '#9bacc1',
  'border-focus': '#245a9b',
  success: '#216949',
  warning: '#89520b',
  danger: '#b32d3b',
  info: '#245a9b',
  'accent-primary': '#245a9b',
  'accent-secondary': '#345f90',
  'accent-hover': '#194a85',
  'accent-active': '#123960',
  'accent-soft': '#e7eff9',
  'shadow-xs': '0 1px 2px rgba(23, 33, 47, 0.06)',
  'shadow-sm': '0 2px 6px rgba(23, 33, 47, 0.07)',
  'shadow-md': '0 6px 18px rgba(23, 33, 47, 0.10)',
  'shadow-lg': '0 12px 32px rgba(23, 33, 47, 0.12)',
  'shadow-xl': '0 24px 56px rgba(23, 33, 47, 0.17)',
  'duration-fast': '110ms',
  'duration-normal': '190ms',
  'duration-slow': '280ms',
  'radius-xs': '3px',
  'radius-sm': '5px',
  'radius-md': '8px',
  'radius-lg': '12px',
  'radius-xl': '16px',
} as const;

/** Compatibility aliases for existing KITE components and terminal shell. */
export const EUROPE_ALIASES = {
  '--bg': 'var(--bg-base)',
  '--bg-surface': 'var(--bg-panel)',
  '--bg-input': 'var(--bg-subtle)',
  '--border': 'var(--border-default)',
  '--border-light': 'var(--border-subtle)',
  '--text-dim': 'var(--text-tertiary)',
  '--text-faint': 'var(--text-muted)',
  '--surface-overlay': 'var(--bg-overlay)',
  '--accent': 'var(--accent-primary)',
  '--brand': lightKiteColor('brand'),
  '--brand-1': lightKiteColor('brand'),
  '--brand-2': lightKiteColor('brand'),
  '--brand-3': lightKiteColor('brand'),
  '--brand-grad': `linear-gradient(95deg, ${lightKiteColor('brand')}, ${lightKiteColor('brand')})`, 
  '--blue': lightKiteColor('blue'),
  '--k-bg': 'var(--bg-elevated)',
  '--k-surface': 'var(--bg-panel)',
  '--k-surface-2': 'var(--bg-subtle)',
  '--k-surface-3': 'var(--bg-panel)',
  '--k-surface-4': 'var(--bg-subtle)',
  '--k-surface-5': 'var(--bg-card)',
  '--k-surface-6': 'var(--bg-subtle)',
  '--k-surface-7': 'var(--bg-subtle)',
  '--k-surface-sunken': 'var(--bg-base)',
  '--k-surface-sunken-2': 'var(--bg-base)',
  '--k-surface-slate': 'var(--bg-subtle)',
  '--k-surface-hover': 'var(--accent-soft)',
  '--k-surface-hover-2': 'var(--bg-subtle)',
  '--k-border': 'var(--border-default)',
  '--k-border-2': 'var(--border-subtle)',
  '--k-border-3': 'var(--border-subtle)',
  '--k-border-slate': 'var(--border-subtle)',
  '--k-border-slate-strong': 'var(--border-default)',
  '--k-border-strong': 'var(--border-strong)',
  '--k-border-strong-2': 'var(--border-strong)',
  '--k-border-strong-3': 'var(--border-strong)',
  '--k-border-strong-4': 'var(--border-strong)',
  '--k-border-focus': 'var(--border-focus)',
  '--k-hairline': 'var(--border-subtle)',
  '--k-hairline-2': 'var(--border-subtle)',
  '--k-hairline-3': 'var(--border-subtle)',
  '--k-text': 'var(--text-primary)',
  '--k-ink-1': 'var(--text-primary)',
  '--k-ink-slate-1': 'var(--text-primary)',
  '--k-ink-3': 'var(--text-secondary)',
  '--k-ink-4': 'var(--text-secondary)',
  '--k-ink-5': 'var(--text-tertiary)',
  '--k-ink-6': 'var(--text-tertiary)',
  '--k-ink-7': 'var(--text-muted)',
  '--k-ink-slate-2': 'var(--text-secondary)',
  '--k-ink-slate-3': 'var(--text-tertiary)',
  '--k-ink-slate-4': 'var(--text-muted)',
  '--k-dim': 'var(--text-tertiary)',
  '--k-dim-2': 'var(--text-tertiary)',
  '--k-faint': 'var(--text-muted)',
  '--k-faint-2': 'var(--text-muted)',
  '--k-faint-3': 'var(--text-muted)',
  '--k-faint-4': 'var(--text-muted)',
  '--k-faint-5': 'var(--text-muted)',
  '--k-faint-6': 'var(--text-muted)',
  // KITE financial and trading controls retain exactly the Light-theme
  // blue/blue-fill values; Europe only changes neutral surfaces and chrome.
  '--k-blue': lightKiteColor('blue'),
  '--k-blue-fill': lightKiteColor('blue-fill'),
  '--k-blue-kite': 'var(--k-kite-blue)',
  '--k-blue-kite-fill': 'var(--k-kite-blue-fill)',
  // Preserve the original KITE orange alongside buy/sell and status colours.
  '--k-brand': 'var(--k-kite-orange)',
  '--k-brand-fill': 'var(--k-kite-orange-fill)',
  '--k-brand-deep': '#d35400',
  '--k-on-accent': 'var(--text-inverse)',
  '--k-warn': lightKiteColor('warn'),
  '--k-warn-ink': lightKiteColor('warn-ink'),
  '--k-warn-deep': lightKiteColor('warn-deep'),
  '--k-border-brand': lightKiteColor('border-brand'),
} as const;

/** CSS vars are scoped to KITE; no global theme state mutation. */
export function europeThemeCss(): string {
  const tokens = Object.entries(EUROPE_TOKENS).map(([name, value]) => '  --' + name + ': ' + value + ';');
  const aliases = Object.entries(EUROPE_ALIASES).map(([name, value]) => '  ' + name + ': ' + value + ';');
  return ':root[data-workspace="kite"][data-appearance="europe"] {\n' + [...tokens, ...aliases].join('\n') + '\n}';
}
