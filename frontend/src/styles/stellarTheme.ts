/**
 * Stellar — the opt-in institutional Sterling presentation system.
 * Two opt-in variants; no copied artwork, external assets or distributed font files.
 * Only neutral surfaces, ink, action chrome, geometry and motion are themed.
 * Trading direction, execution, status, broker state and chart studies are immutable.
 */
import { MAGIC_NEUTRAL_ROLES } from './magicTheme';

export const STELLAR_PRESETS = ['stellar', 'stellar-dark'] as const;
export type StellarPreset = (typeof STELLAR_PRESETS)[number];
export const isStellarPreset = (id: string | undefined): id is StellarPreset =>
  (STELLAR_PRESETS as readonly string[]).includes(id ?? '');

/** Match the catalog's dark-compatible bases; use the same rule in every surface. */
export const isActiveStellarAppearance = (id: string | undefined, base: string): boolean =>
  id === 'stellar' ? base === 'light' : id === 'stellar-dark' && (base === 'dark' || base === 'grey');

/** Pure white paper shared by every raised light surface and inverse text. */
const PAPER = '#ffffff';
/** One readable secondary ink for tertiary, muted and disabled light text. */
const QUIET_INK = '#606d77';

const light = {
  'bg-base': '#f6f7f6',
  'bg-elevated': PAPER,
  'bg-subtle': '#eef1ef',
  'bg-card': PAPER,
  'bg-panel': PAPER,
  'bg-floating': PAPER,
  'bg-overlay': 'rgba(15, 23, 32, 0.40)',
  'text-primary': '#1b2329',
  'text-secondary': '#52606a',
  'text-tertiary': QUIET_INK,
  'text-muted': QUIET_INK,
  'text-disabled': QUIET_INK,
  'text-inverse': PAPER,
  'border-subtle': '#e2e7e4',
  'border-default': '#d6deda',
  'border-strong': '#a2b0a8',
  'border-focus': '#99512d',
  'accent-primary': '#92502b',
  'accent-secondary': '#aa6841',
  'accent-hover': '#7e4020',
  'accent-active': '#68341c',
  'accent-soft': '#f2e7dc',
  'accent-glow': 'rgba(146, 80, 43, 0.17)',
  'shadow-xs': '0 1px 2px rgba(32, 26, 22, 0.06)',
  'shadow-sm': '0 2px 7px rgba(32, 26, 22, 0.08)',
  'shadow-md': '0 7px 20px rgba(32, 26, 22, 0.11)',
  'shadow-lg': '0 15px 36px rgba(32, 26, 22, 0.16)',
  'shadow-xl': '0 24px 56px rgba(32, 26, 22, 0.22)',
  'duration-fast': '150ms',
  'duration-normal': '150ms',
  'duration-slow': '150ms',
  'radius-xs': '4px',
  'radius-sm': '6px',
  'radius-md': '8px',
  'radius-lg': '10px',
  'radius-xl': '12px',
} as const;

export type StellarTokens = { readonly [K in keyof typeof light]: string };

const dark: StellarTokens = {
  'bg-base': '#0b1018',
  'bg-elevated': '#111824',
  'bg-subtle': '#1b2533',
  'bg-card': '#141d29',
  'bg-panel': '#141d29',
  'bg-floating': '#1c2838',
  'bg-overlay': 'rgba(0, 0, 0, 0.68)',
  'text-primary': '#edf2f7',
  'text-secondary': '#b8c4d2',
  'text-tertiary': '#a5b3c4',
  'text-muted': '#97a8bd',
  'text-disabled': '#889bb1',
  'text-inverse': '#0f1115',
  'border-subtle': '#283446',
  'border-default': '#35465c',
  'border-strong': '#60748e',
  'border-focus': '#e2a77c',
  'accent-primary': '#dea073',
  'accent-secondary': '#edb894',
  'accent-hover': '#ebae83',
  'accent-active': '#c68558',
  'accent-soft': '#34261f',
  'accent-glow': 'rgba(222, 160, 115, 0.20)',
  'shadow-xs': '0 1px 2px rgba(0, 0, 0, 0.34)',
  'shadow-sm': '0 2px 7px rgba(0, 0, 0, 0.38)',
  'shadow-md': '0 7px 20px rgba(0, 0, 0, 0.43)',
  'shadow-lg': '0 15px 36px rgba(0, 0, 0, 0.52)',
  'shadow-xl': '0 24px 56px rgba(0, 0, 0, 0.64)',
  'duration-fast': '150ms',
  'duration-normal': '150ms',
  'duration-slow': '150ms',
  'radius-xs': '4px',
  'radius-sm': '6px',
  'radius-md': '8px',
  'radius-lg': '10px',
  'radius-xl': '12px',
};

export const STELLAR_LIGHT_TOKENS: StellarTokens = light;
export const STELLAR_DARK_TOKENS: StellarTokens = dark;

function aliases(isDark: boolean): Record<string, string> {
  // Reuse the existing vetted neutral mapping. No market/BUY/SELL or alert
  // semantic tokens are included in MAGIC_NEUTRAL_ROLES.
  const neutral = Object.fromEntries(
    Object.entries(MAGIC_NEUTRAL_ROLES).map(([name, role]) => [`--k-${name}`, `var(--${role})`]),
  );
  return {
    '--bg': 'var(--bg-base)',
    '--bg-surface': 'var(--bg-panel)',
    '--bg-input': 'var(--bg-subtle)',
    '--border': 'var(--border-default)',
    '--border-light': 'var(--border-subtle)',
    '--text-dim': 'var(--text-tertiary)',
    '--text-faint': 'var(--text-muted)',
    '--surface-overlay': 'var(--bg-overlay)',
    '--color-bg-body': 'var(--bg-base)',
    '--color-bg-default': 'var(--bg-card)',
    '--color-text-default': 'var(--text-primary)',
    // Do NOT alias --accent. Sterling uses that token for BUY/profit green
    // and as a fallback for terminal green indicators. Its meaning is immutable.
    ...neutral,
    '--k-border-focus': 'var(--border-focus)',
    // Preserve --k-on-accent; it is paired with canonical Kite filled buttons.
    '--st-ui-canvas': 'var(--bg-base)',
    '--st-ui-surface': 'var(--bg-card)',
    '--st-ui-surface-muted': 'var(--bg-subtle)',
    '--st-ui-surface-hover': 'var(--accent-soft)',
    '--st-ui-selected': 'var(--accent-soft)',
    '--st-ui-line': 'var(--border-subtle)',
    '--st-ui-line-strong': 'var(--border-default)',
    '--st-ui-ink': 'var(--text-primary)',
    '--st-ui-ink-muted': 'var(--text-secondary)',
    '--st-ui-shadow': 'var(--shadow-sm)',
    '--st-ui-shadow-overlay': 'var(--shadow-xl)',
    // SDL chrome must inherit the selected appearance, not its default blue-grey
    // canvases. Trading/status roles and workspace accent roles are untouched.
    '--sdl-bg-canvas': 'var(--bg-base)',
    '--sdl-bg-surface': 'var(--bg-card)',
    '--sdl-bg-raised': 'var(--bg-floating)',
    '--sdl-bg-subtle': 'var(--bg-subtle)',
    '--sdl-border-default': 'var(--border-default)',
    '--sdl-border-strong': 'var(--border-strong)',
    '--sdl-text-primary': 'var(--text-primary)',
    '--sdl-text-secondary': 'var(--text-secondary)',
    '--sdl-text-tertiary': 'var(--text-tertiary)',
    // --sdl-text-on-accent belongs to each workspace identity; retain
    // canonical Kite/Echo/Space foregrounds for its existing action fills.
    '--sdl-scrim': 'var(--bg-overlay)',
    '--sdl-font-sans': 'var(--app-font)',
    '--sdl-elevation-1': 'var(--shadow-xs)',
    '--sdl-elevation-2': 'var(--shadow-md)',
    '--sdl-elevation-3': 'var(--shadow-xl)',
    '--kite-europe-option-selected': 'var(--accent-soft)',
    '--kite-europe-option-muted-overlay': isDark ? 'rgba(222,160,115,.08)' : 'rgba(146,80,43,.05)',
    '--kite-europe-option-strike-bg': 'var(--text-secondary)',
    '--kite-europe-shadow-xs': 'var(--shadow-xs)',
    '--kite-europe-shadow-md': 'var(--shadow-md)',
    '--kite-europe-shadow-lg': 'var(--shadow-lg)',
    '--kite-europe-shadow-xl': 'var(--shadow-xl)',
    '--kite-europe-header-hover': isDark ? 'rgba(255,255,255,.08)' : 'rgba(255,255,255,.3)',
    '--kite-europe-switch-track': isDark ? 'rgba(255,255,255,.25)' : 'rgba(32,26,22,.2)',
    '--kite-europe-backdrop-soft': isDark ? 'rgba(0,0,0,.42)' : 'rgba(32,26,22,.14)',
    '--kite-europe-neutral-bg': 'var(--bg-subtle)',
    '--kite-europe-orders-icon-bg': 'var(--bg-subtle)',
    '--kite-europe-border': 'var(--border-subtle)',
    '--kite-europe-product-mis-bg': 'var(--accent-soft)',
    '--kite-europe-selected-row': 'var(--accent-soft)',
    '--kite-europe-watchlist-row-hover': isDark ? 'rgba(222,160,115,.07)' : 'rgba(146,80,43,.05)',
    '--kite-europe-terminal-title': 'var(--text-primary)',
  };
}

/** Action chrome for non-Kite workspaces. Kite retains canonical identity. */
export const STELLAR_CHROME_ACTION = {
  '--k-on-brand': 'var(--k-on-orange)',
  '--k-brand': 'var(--k-kite-orange)',
  '--k-brand-fill': 'var(--k-kite-orange-fill)',
  '--brand': 'var(--k-kite-orange)',
  '--brand-1': 'var(--k-kite-orange)',
  '--brand-2': 'var(--accent-secondary)',
  '--brand-3': 'var(--k-kite-orange)',
  '--brand-grad': 'linear-gradient(var(--k-kite-orange), var(--k-kite-orange))',
  // Home/Administration brand controls use the exact Kite orange and its paired text.
  '--sdl-text-on-accent': 'var(--k-on-brand)',
} as const;

export const STELLAR_CHART_NEUTRALS = {
  stellar: { bg: light['bg-elevated'], surface: light['bg-panel'], surfaceHover: light['accent-soft'],
    border: light['border-default'], text: light['text-primary'], dim: light['text-muted'] },
  'stellar-dark': { bg: dark['bg-elevated'], surface: dark['bg-panel'], surfaceHover: dark['accent-soft'],
    border: dark['border-default'], text: dark['text-primary'], dim: dark['text-muted'] },
} as const;

export function stellarChartColors(preset: string, isDark: boolean) {
  if (preset === 'stellar' && !isDark) return STELLAR_CHART_NEUTRALS.stellar;
  if (preset === 'stellar-dark' && isDark) return STELLAR_CHART_NEUTRALS['stellar-dark'];
  return undefined;
}

export function stellarThemeCss(): string {
  const declarations = (entries: Record<string, string>, prefix = '') =>
    Object.entries(entries).map(([key, value]) => `  ${prefix}${key}: ${value};`).join('\n');
  const variant = (id: StellarPreset, tokens: StellarTokens, isDark: boolean) =>
    `html:root[data-appearance="${id}"] {\n${declarations(tokens, '--')}\n${declarations(aliases(isDark))}\n}`;
  return [
    variant('stellar', light, false),
    variant('stellar-dark', dark, true),
    `:is(html:root[data-appearance="stellar"], html:root[data-appearance="stellar-dark"]):not([data-workspace="kite"]):not([data-workspace="tv"]):not([data-workspace="radio"]) {\n${declarations(STELLAR_CHROME_ACTION)}\n  --sdl-accent: var(--k-brand-fill);\n}`,
  ].join('\n');
}
