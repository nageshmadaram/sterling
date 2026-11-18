/**
 * App-wide Magic theme tokens, in a Light ("Magic") and a Dark ("Magic Dark")
 * variant.
 *
 * Unlike Europe, Magic is not KITE-only: it re-skins the neutral surfaces, ink
 * and chrome of every workspace (Home, Administration, KITE, and the TV/Radio
 * shells). It never touches trading semantics — buy/sell green/red, P&L,
 * chart studies, status tints, Kite orange/blue identity inside KITE — nor
 * native video/artwork inside the media players.
 *
 * The selector is `html:root[data-appearance=…]` so it outranks the
 * `:root[data-theme=…]` blocks in globals.css / copilotSystem.css, which load
 * after this injected stylesheet.
 */
import { THEME_TOKENS } from './theme';

export const MAGIC_PRESET_IDS = ['magic', 'magic-dark'] as const;
export type MagicPresetId = (typeof MAGIC_PRESET_IDS)[number];
export const isMagicPreset = (id: string | undefined): id is MagicPresetId =>
  (MAGIC_PRESET_IDS as readonly string[]).includes(id ?? '');

/** Pure white paper shared by every raised light surface and inverse text. */
const PAPER = '#ffffff';

/** Enchanted light: pale lavender canvas, white panels, amethyst accent, gold focus. */
export const MAGIC_LIGHT_TOKENS = {
  'bg-base': '#f6f3fc',
  'bg-elevated': PAPER,
  'bg-subtle': '#efe9f9',
  'bg-card': PAPER,
  'bg-panel': '#fbf9ff',
  'bg-overlay': 'rgba(31, 22, 56, 0.48)',
  'bg-floating': PAPER,
  'text-primary': '#1f1638',
  'text-secondary': '#463c63',
  'text-tertiary': '#574c74',
  'text-muted': '#5a4f77',
  'text-disabled': '#6e6588',
  'text-inverse': PAPER,
  'border-subtle': '#e6def4',
  'border-default': '#d2c6ea',
  'border-strong': '#a897cc',
  'border-focus': '#a0700a',
  success: '#1d6a46',
  warning: '#875200',
  danger: '#ad2840',
  info: '#4b3fb0',
  'accent-primary': '#6a3dc4',
  'accent-secondary': '#7c4fd6',
  'accent-hover': '#5e33b0',
  'accent-active': '#4f2896',
  'accent-soft': '#efe7fd',
  'accent-glow': 'rgba(124, 79, 214, 0.22)',
  gold: '#8a5f00',
  'gold-soft': 'rgba(233, 196, 107, 0.28)',
  'shadow-xs': '0 1px 2px rgba(48, 26, 102, 0.07)',
  'shadow-sm': '0 2px 6px rgba(48, 26, 102, 0.08)',
  'shadow-md': '0 6px 18px rgba(48, 26, 102, 0.11)',
  'shadow-lg': '0 12px 32px rgba(48, 26, 102, 0.14)',
  'shadow-xl': '0 24px 56px rgba(48, 26, 102, 0.20)',
  'duration-fast': '120ms',
  'duration-normal': '200ms',
  'duration-slow': '320ms',
  'radius-xs': '4px',
  'radius-sm': '6px',
  'radius-md': '10px',
  'radius-lg': '14px',
  'radius-xl': '18px',
} as const;

export type MagicTokens = { readonly [K in keyof typeof MAGIC_LIGHT_TOKENS]: string };

/** Arcane night: indigo-black canvas, layered violet panels, lavender accent, gold focus. */
export const MAGIC_DARK_TOKENS: MagicTokens = {
  'bg-base': '#0e0b1a',
  'bg-elevated': '#15112a',
  'bg-subtle': '#1d1836',
  'bg-card': '#17132d',
  'bg-panel': '#1a1531',
  'bg-overlay': 'rgba(5, 3, 14, 0.66)',
  'bg-floating': '#1f1a3a',
  'text-primary': '#f1ecff',
  'text-secondary': '#d0c8ea',
  'text-tertiary': '#b6acd8',
  'text-muted': '#aaa0cc',
  'text-disabled': '#8a80ad',
  'text-inverse': '#120d22',
  'border-subtle': '#2a2348',
  'border-default': '#3a3160',
  'border-strong': '#5a4d8a',
  'border-focus': '#e9c46b',
  success: '#5fd394',
  warning: '#f2b85f',
  danger: '#ff8595',
  info: '#aea2ff',
  'accent-primary': '#b9a0ff',
  'accent-secondary': '#c9b3ff',
  'accent-hover': '#c7b2ff',
  'accent-active': '#a688f7',
  'accent-soft': '#2a2250',
  'accent-glow': 'rgba(185, 160, 255, 0.24)',
  gold: '#e9c46b',
  'gold-soft': 'rgba(233, 196, 107, 0.16)',
  'shadow-xs': '0 1px 2px rgba(0, 0, 0, 0.40)',
  'shadow-sm': '0 2px 6px rgba(0, 0, 0, 0.42)',
  'shadow-md': '0 6px 18px rgba(0, 0, 0, 0.46)',
  'shadow-lg': '0 12px 32px rgba(0, 0, 0, 0.52)',
  'shadow-xl': '0 24px 56px rgba(0, 0, 0, 0.60)',
  'duration-fast': '120ms',
  'duration-normal': '200ms',
  'duration-slow': '320ms',
  'radius-xs': '4px',
  'radius-sm': '6px',
  'radius-md': '10px',
  'radius-lg': '14px',
  'radius-xl': '18px',
};

/** Status chip backgrounds; each is contrast-tested against its foreground. */
const STATUS_SURFACES = {
  light: { success: '#e6f5ec', warning: '#fdf1dc', danger: '#fdebef', nrmlBg: '#f3eafb', nrmlInk: '#7a3aa8' },
  dark: { success: '#12291e', warning: '#2e2412', danger: '#33141c', nrmlBg: '#2b1d45', nrmlInk: '#d7b8ff' },
} as const;

/**
 * Every `--k-*` neutral (surface, border, hairline, ink) maps onto a Magic
 * role. Trading and identity tokens (green/red/blue/orange/brand, status
 * tints, warm tints, border-brand) are deliberately absent, so they keep the
 * active Light/Dark base value.
 */
export const MAGIC_NEUTRAL_ROLES: Readonly<Record<string, string>> = {
  bg: 'bg-elevated',
  surface: 'bg-panel',
  'surface-2': 'bg-subtle',
  'surface-3': 'bg-panel',
  'surface-4': 'bg-subtle',
  'surface-5': 'bg-card',
  'surface-6': 'bg-subtle',
  'surface-7': 'bg-subtle',
  'surface-hover': 'accent-soft',
  'surface-hover-2': 'bg-subtle',
  'surface-sunken': 'bg-base',
  'surface-sunken-2': 'bg-base',
  'surface-slate': 'bg-subtle',
  border: 'border-default',
  'border-2': 'border-subtle',
  'border-3': 'border-subtle',
  'border-slate': 'border-subtle',
  'border-slate-strong': 'border-default',
  'border-strong': 'border-strong',
  'border-strong-2': 'border-strong',
  'border-strong-3': 'border-strong',
  'border-strong-4': 'border-strong',
  hairline: 'border-subtle',
  'hairline-2': 'border-subtle',
  'hairline-3': 'border-subtle',
  'ink-1': 'text-primary',
  'ink-slate-1': 'text-primary',
  text: 'text-primary',
  'ink-slate-2': 'text-secondary',
  'ink-3': 'text-secondary',
  'ink-4': 'text-secondary',
  'ink-5': 'text-tertiary',
  'ink-6': 'text-tertiary',
  'ink-slate-3': 'text-tertiary',
  dim: 'text-tertiary',
  'dim-2': 'text-tertiary',
  'ink-slate-4': 'text-muted',
  faint: 'text-muted',
  'faint-2': 'text-muted',
  'faint-3': 'text-muted',
  'ink-7': 'text-muted',
  'faint-4': 'text-muted',
  'faint-5': 'text-muted',
  'faint-6': 'text-muted',
};

/** Compatibility aliases shared by both variants (role → var(--role)). */
function magicAliases(variant: 'light' | 'dark'): Record<string, string> {
  const status = STATUS_SURFACES[variant];
  const neutrals = Object.fromEntries(
    Object.entries(MAGIC_NEUTRAL_ROLES).map(([name, role]) => [`--k-${name}`, `var(--${role})`]),
  );
  return {
    // Legacy app-shell and terminal variables.
    '--bg': 'var(--bg-base)',
    '--bg-surface': 'var(--bg-panel)',
    '--bg-input': 'var(--bg-subtle)',
    '--border': 'var(--border-default)',
    '--border-light': 'var(--border-subtle)',
    '--text-dim': 'var(--text-tertiary)',
    '--text-faint': 'var(--text-muted)',
    '--surface-overlay': 'var(--bg-overlay)',
    '--accent': 'var(--accent-primary)',
    ...neutrals,
    '--k-border-focus': 'var(--border-focus)',
    '--k-on-accent': 'var(--text-inverse)',
    // Copilot design-system roles used by Home, Administration and dialogs.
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
    // KITE presentation hooks. Components already read these (named for the
    // Europe increment that introduced them) with literal fallbacks, so Light,
    // Dark and Grey renderings are unchanged when no semantic preset is set.
    '--kite-europe-option-selected': 'var(--accent-soft)',
    '--kite-europe-option-muted-overlay': variant === 'light' ? 'rgba(48, 26, 102, 0.04)' : 'rgba(185, 160, 255, 0.06)',
    '--kite-europe-option-strike-bg': 'var(--text-secondary)',
    '--kite-europe-shadow-xs': 'var(--shadow-xs)',
    '--kite-europe-shadow-md': 'var(--shadow-md)',
    '--kite-europe-shadow-lg': 'var(--shadow-lg)',
    '--kite-europe-shadow-xl': 'var(--shadow-xl)',
    '--kite-europe-header-hover': 'rgba(255, 255, 255, 0.25)',
    '--kite-europe-switch-track': 'rgba(255, 255, 255, 0.35)',
    '--kite-europe-backdrop-soft': variant === 'light' ? 'rgba(31, 22, 56, 0.12)' : 'rgba(5, 3, 14, 0.40)',
    '--kite-europe-success-bg': status.success,
    '--kite-europe-warning-bg': status.warning,
    '--kite-europe-danger-bg': status.danger,
    '--kite-europe-neutral-bg': 'var(--bg-subtle)',
    '--kite-europe-orders-icon-bg': 'var(--bg-subtle)',
    '--kite-europe-border': 'var(--border-subtle)',
    '--kite-europe-product-nrml-bg': status.nrmlBg,
    '--kite-europe-product-nrml-ink': status.nrmlInk,
    '--kite-europe-product-mis-bg': 'var(--accent-soft)',
    '--kite-europe-selected-row': 'var(--accent-soft)',
    '--kite-europe-success': 'var(--success)',
    '--kite-europe-danger': 'var(--danger)',
    '--kite-europe-warning': 'var(--warning)',
    '--kite-europe-watchlist-row-hover': variant === 'light' ? 'rgba(106, 61, 196, 0.06)' : 'rgba(185, 160, 255, 0.07)',
    '--kite-europe-terminal-title': 'var(--text-primary)',
  };
}

export const MAGIC_LIGHT_ALIASES = magicAliases('light');
export const MAGIC_DARK_ALIASES = magicAliases('dark');

/**
 * Outside KITE the app chrome adopts the Magic accent (focus rings, selected
 * tabs, primary actions). Inside KITE the Kite orange/blue identity stays, as
 * with Europe.
 */
export const MAGIC_CHROME_ACCENT = {
  '--k-on-brand': 'var(--text-inverse)',
  '--k-brand': 'var(--accent-primary)',
  '--k-brand-fill': 'var(--accent-primary)',
  '--brand': 'var(--accent-primary)',
  '--brand-1': 'var(--accent-primary)',
  '--brand-2': 'var(--accent-secondary)',
  '--brand-3': 'var(--gold)',
  '--brand-grad': 'linear-gradient(95deg, var(--accent-primary), var(--accent-secondary))',
} as const;

/**
 * Canvas renderers need resolved colour strings. Only neutral/UI roles are
 * overridden; financial gain/loss, study and indicator colours stay with the
 * chart's own Light/Dark palette.
 */
export const MAGIC_CHART_COLOR_OVERRIDES: Readonly<Record<MagicPresetId, Readonly<Record<'bg' | 'surface' | 'surfaceHover' | 'border' | 'text' | 'dim', string>>>> = {
  magic: {
    bg: MAGIC_LIGHT_TOKENS['bg-elevated'],
    surface: MAGIC_LIGHT_TOKENS['bg-panel'],
    surfaceHover: MAGIC_LIGHT_TOKENS['accent-soft'],
    border: MAGIC_LIGHT_TOKENS['border-default'],
    text: MAGIC_LIGHT_TOKENS['text-primary'],
    dim: MAGIC_LIGHT_TOKENS['text-muted'],
  },
  'magic-dark': {
    bg: MAGIC_DARK_TOKENS['bg-elevated'],
    surface: MAGIC_DARK_TOKENS['bg-panel'],
    surfaceHover: MAGIC_DARK_TOKENS['accent-soft'],
    border: MAGIC_DARK_TOKENS['border-default'],
    text: MAGIC_DARK_TOKENS['text-primary'],
    dim: MAGIC_DARK_TOKENS['text-muted'],
  },
};

/** Chart neutrals for the active preset, or undefined when Magic does not apply to this base. */
export function magicChartColors(preset: string, dark: boolean) {
  if (preset === 'magic' && !dark) return MAGIC_CHART_COLOR_OVERRIDES.magic;
  if (preset === 'magic-dark' && dark) return MAGIC_CHART_COLOR_OVERRIDES['magic-dark'];
  return undefined;
}

const declarations = (entries: Record<string, string>, prefix = '') =>
  Object.entries(entries).map(([name, value]) => '  ' + prefix + name + ': ' + value + ';');

/** Token stylesheet for both variants; installed beside themeCss() and europeThemeCss(). */
export function magicThemeCss(): string {
  const variant = (id: MagicPresetId, tokens: MagicTokens, aliases: Record<string, string>) =>
    `html:root[data-appearance="${id}"] {\n` + [...declarations(tokens, '--'), ...declarations(aliases)].join('\n') + '\n}';
  return [
    variant('magic', MAGIC_LIGHT_TOKENS, MAGIC_LIGHT_ALIASES),
    variant('magic-dark', MAGIC_DARK_TOKENS, MAGIC_DARK_ALIASES),
    ':is(html:root[data-appearance="magic"], html:root[data-appearance="magic-dark"]):not([data-workspace="kite"]) {\n'
      + declarations(MAGIC_CHROME_ACCENT).join('\n') + '\n}',
  ].join('\n');
}

/** Canonical KITE neutrals (surfaces, borders, hairlines, ink); tests assert each has a Magic role. */
export const KITE_NEUTRAL_TOKEN_NAMES = THEME_TOKENS
  .map(([name]) => name)
  .filter(name => /^(surface(?!-warm)|bg$|border(?!-brand)|hairline|ink|text$|dim|faint)/.test(name));
