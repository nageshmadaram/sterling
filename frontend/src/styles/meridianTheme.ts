/**
 * Meridian: Sterling's quiet, precise presentation system (Light and Dark).
 *
 * Design rules come from three public projects, applied as constraints:
 * - Impeccable: deliberate type, tinted neutrals (no pure grey), flat surfaces
 *   (no nested cards, no gradient fills, no icon tiles), AA contrast everywhere.
 * - Ponytail: reuse before building. Meridian is a token dictionary on the
 *   existing Magic/Stellar cascade (same neutral-role map, same alias names),
 *   not a new component layer. Native CSS only (color-mix, :focus-visible,
 *   prefers-reduced-motion).
 * - SlopMonster: every visible string in the theme UI is plain and specific
 *   (checked by scripts/audit-meridian.mjs).
 *
 * Meridian re-skins neutral surfaces, ink, chrome, geometry and motion in every
 * workspace. It never touches trading semantics (buy/sell green/red, P&L,
 * status tints, chart studies, Kite orange/blue identity inside KITE) or native
 * video/artwork in the media players.
 *
 * Selector is `html:root[data-appearance=…]` so it outranks the
 * `:root[data-theme=…]` blocks in globals.css / copilotSystem.css.
 */
import { MAGIC_NEUTRAL_ROLES } from './magicTheme';

/** Pure white paper, shared by every raised light surface and inverse text. */
const PAPER = '#ffffff';
/** Teal-black (light) and black (dark) that every shadow is mixed from. */
const LIGHT_SHADOW = '#0c201e';
const DARK_SHADOW = '#000000';
const shade = (color: string, pct: number) => `color-mix(in srgb, ${color} ${pct}%, transparent)`;
/** One value for every red (or Kite blue) trading token in the contrast option. */
const reds = (value: string) =>
  ({ '--k-red': value, '--k-red-strong': value, '--k-red-deep': value, '--k-red-muted': value, '--k-red-brick': value }) as const;
const blues = (value: string) => ({ '--k-blue': value, '--k-blue-kite': value, '--k-kite-blue': value }) as const;

export const MERIDIAN_PRESETS = ['meridian', 'meridian-dark'] as const;
export type MeridianPreset = (typeof MERIDIAN_PRESETS)[number];
export const isMeridianPreset = (id: string | undefined): id is MeridianPreset =>
  (MERIDIAN_PRESETS as readonly string[]).includes(id ?? '');

/** Same dark-compatible base rule as Stellar: Meridian Dark also runs on the legacy Grey base. */
export const isActiveMeridianAppearance = (id: string | undefined, base: string): boolean =>
  id === 'meridian' ? base === 'light' : id === 'meridian-dark' && (base === 'dark' || base === 'grey');

/** Paper tinted toward the teal accent; deep teal action; amber focus ring so focus never reads as "selected". */
const light = {
  'bg-base': '#f2f4f4',
  'bg-elevated': PAPER,
  'bg-subtle': '#e9eded',
  'bg-card': PAPER,
  'bg-panel': '#fafbfb',
  'bg-floating': PAPER,
  'bg-overlay': 'color-mix(in srgb, #0c1817 46%, transparent)',
  'text-primary': '#14201f',
  'text-secondary': '#364443',
  'text-tertiary': '#43524f',
  'text-muted': '#4a5a57',
  'text-disabled': '#5b6b68',
  'text-inverse': PAPER,
  'border-subtle': '#dde3e2',
  'border-default': '#c9d2d0',
  'border-strong': '#798986',
  'border-focus': '#9a4a00',
  success: '#1b6b3f',
  warning: '#8a5300',
  danger: '#b0243a',
  info: '#2c55a0',
  'accent-primary': '#0b6670',
  'accent-secondary': '#0e7a85',
  'accent-hover': '#095860',
  'accent-active': '#07474e',
  'accent-soft': '#dff0f1',
  'accent-glow': 'color-mix(in srgb, #0b6670 18%, transparent)',
  'shadow-xs': `0 1px 2px ${shade(LIGHT_SHADOW, 6)}`,
  'shadow-sm': `0 1px 3px ${shade(LIGHT_SHADOW, 8)}`,
  'shadow-md': `0 4px 12px ${shade(LIGHT_SHADOW, 10)}`,
  'shadow-lg': `0 10px 28px ${shade(LIGHT_SHADOW, 14)}`,
  'shadow-xl': `0 20px 48px ${shade(LIGHT_SHADOW, 20)}`,
  'duration-fast': '120ms',
  'duration-normal': '160ms',
  'duration-slow': '240ms',
  'radius-xs': '3px',
  'radius-sm': '5px',
  'radius-md': '7px',
  'radius-lg': '10px',
  'radius-xl': '12px',
} as const;

export type MeridianTokens = { readonly [K in keyof typeof light]: string };

const dark: MeridianTokens = {
  'bg-base': '#0c1413',
  'bg-elevated': '#111b1a',
  'bg-subtle': '#1a2625',
  'bg-card': '#131e1d',
  'bg-panel': '#162221',
  'bg-floating': '#1b2928',
  'bg-overlay': 'color-mix(in srgb, #020808 68%, transparent)',
  'text-primary': '#eaf2f1',
  'text-secondary': '#c3d0ce',
  'text-tertiary': '#aebdba',
  'text-muted': '#9fb0ad',
  'text-disabled': '#8a9b98',
  'text-inverse': '#0a1211',
  'border-subtle': '#243332',
  'border-default': '#31433f',
  'border-strong': '#566b67',
  'border-focus': '#f0b36b',
  success: '#5cd09a',
  warning: '#f0b45c',
  danger: '#ff8c9a',
  info: '#8fb4f2',
  'accent-primary': '#5cc7cf',
  'accent-secondary': '#7ad6dc',
  'accent-hover': '#74d2d8',
  'accent-active': '#46b3bb',
  'accent-soft': '#16302f',
  'accent-glow': 'color-mix(in srgb, #5cc7cf 22%, transparent)',
  'shadow-xs': `0 1px 2px ${shade(DARK_SHADOW, 36)}`,
  'shadow-sm': `0 1px 3px ${shade(DARK_SHADOW, 40)}`,
  'shadow-md': `0 4px 12px ${shade(DARK_SHADOW, 44)}`,
  'shadow-lg': `0 10px 28px ${shade(DARK_SHADOW, 52)}`,
  'shadow-xl': `0 20px 48px ${shade(DARK_SHADOW, 62)}`,
  'duration-fast': '120ms',
  'duration-normal': '160ms',
  'duration-slow': '240ms',
  'radius-xs': '3px',
  'radius-sm': '5px',
  'radius-md': '7px',
  'radius-lg': '10px',
  'radius-xl': '12px',
};

export const MERIDIAN_LIGHT_TOKENS: MeridianTokens = light;
export const MERIDIAN_DARK_TOKENS: MeridianTokens = dark;

/** Status chip surfaces; each is contrast-tested against its foreground. */
const STATUS_SURFACES = {
  light: { success: '#edf7f1', warning: '#fbeed6', danger: '#fbe8eb', nrmlBg: '#e3eef6', nrmlInk: '#1f4f7a' },
  dark: { success: '#12291e', warning: '#2e2412', danger: '#33141c', nrmlBg: '#14283a', nrmlInk: '#9cc7ee' },
} as const;
export const MERIDIAN_STATUS_SURFACES = STATUS_SURFACES;

// shortcut: aliases are re-declared here instead of shared with Magic/Stellar
// because both hard-code their own accent tints. Fold into one factory when a
// fourth token theme lands.
function aliases(isDark: boolean): Record<string, string> {
  const status = STATUS_SURFACES[isDark ? 'dark' : 'light'];
  // Only neutral roles. No trading, status-tint or Kite identity token is mapped.
  const neutrals = Object.fromEntries(
    Object.entries(MAGIC_NEUTRAL_ROLES).map(([name, role]) => [`--k-${name}`, `var(--${role})`]),
  );
  // Tints follow the active accent (teal by default; see MERIDIAN_ACCENTS).
  const tint = 'var(--accent-primary)';
  const mix = (color: string, pct: number) => `color-mix(in srgb, ${color} ${pct}%, transparent)`;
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
    // --accent is deliberately NOT aliased: Sterling uses it for BUY/profit green.
    ...neutrals,
    '--k-border-focus': 'var(--border-focus)',
    '--k-on-accent': 'var(--text-inverse)',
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
    '--sdl-bg-canvas': 'var(--bg-base)',
    '--sdl-bg-surface': 'var(--bg-card)',
    '--sdl-bg-raised': 'var(--bg-floating)',
    '--sdl-bg-subtle': 'var(--bg-subtle)',
    '--sdl-border-default': 'var(--border-default)',
    '--sdl-border-strong': 'var(--border-strong)',
    '--sdl-text-primary': 'var(--text-primary)',
    '--sdl-text-secondary': 'var(--text-secondary)',
    '--sdl-text-tertiary': 'var(--text-tertiary)',
    '--sdl-scrim': 'var(--bg-overlay)',
    '--sdl-font-sans': 'var(--app-font)',
    '--sdl-elevation-1': 'var(--shadow-xs)',
    '--sdl-elevation-2': 'var(--shadow-md)',
    '--sdl-elevation-3': 'var(--shadow-xl)',
    '--kite-europe-option-selected': 'var(--accent-soft)',
    '--kite-europe-option-muted-overlay': mix(tint, isDark ? 7 : 4),
    '--kite-europe-option-strike-bg': 'var(--text-secondary)',
    '--kite-europe-shadow-xs': 'var(--shadow-xs)',
    '--kite-europe-shadow-md': 'var(--shadow-md)',
    '--kite-europe-shadow-lg': 'var(--shadow-lg)',
    '--kite-europe-shadow-xl': 'var(--shadow-xl)',
    '--kite-europe-header-hover': shade(PAPER, isDark ? 8 : 28),
    '--kite-europe-switch-track': isDark ? shade(PAPER, 28) : shade(LIGHT_SHADOW, 22),
    '--kite-europe-backdrop-soft': isDark ? 'color-mix(in srgb, #020808 42%, transparent)' : 'color-mix(in srgb, #0c1817 14%, transparent)',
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
    '--kite-europe-watchlist-row-hover': mix(tint, isDark ? 8 : 5),
    '--kite-europe-terminal-title': 'var(--text-primary)',
    // Meridian-only roles used by meridian.css.
    '--mr-ink-on-tint': 'var(--text-primary)',
    '--mr-hairline': 'color-mix(in srgb, var(--border-subtle) 70%, transparent)',
  };
}

export const MERIDIAN_LIGHT_ALIASES = aliases(false);
export const MERIDIAN_DARK_ALIASES = aliases(true);

/**
 * Outside KITE the app chrome adopts the Meridian accent. Solid fill only:
 * `--brand-grad` is a flat two-stop of one colour so legacy gradient consumers
 * render a solid, never a purple-to-blue wash. Inside KITE the Kite identity stays.
 */
export const MERIDIAN_CHROME_ACCENT = {
  '--k-on-brand': 'var(--text-inverse)',
  '--k-brand': 'var(--accent-primary)',
  '--k-brand-fill': 'var(--accent-primary)',
  '--brand': 'var(--accent-primary)',
  '--brand-1': 'var(--accent-primary)',
  '--brand-2': 'var(--accent-primary)',
  '--brand-3': 'var(--accent-primary)',
  '--brand-grad': 'linear-gradient(var(--accent-primary), var(--accent-primary))',
  '--sdl-text-on-accent': 'var(--k-on-accent)',
} as const;

/** Canvas renderers need resolved colour strings; neutrals only. */
export const MERIDIAN_CHART_NEUTRALS = {
  meridian: { bg: light['bg-elevated'], surface: light['bg-panel'], surfaceHover: light['accent-soft'],
    border: light['border-default'], text: light['text-primary'], dim: light['text-muted'] },
  'meridian-dark': { bg: dark['bg-elevated'], surface: dark['bg-panel'], surfaceHover: dark['accent-soft'],
    border: dark['border-default'], text: dark['text-primary'], dim: dark['text-muted'] },
} as const;

/** Chart neutrals for the active preset, or undefined when Meridian does not apply to this base. */
export function meridianChartColors(preset: string, isDark: boolean) {
  if (preset === 'meridian' && !isDark) return MERIDIAN_CHART_NEUTRALS.meridian;
  if (preset === 'meridian-dark' && isDark) return MERIDIAN_CHART_NEUTRALS['meridian-dark'];
  return undefined;
}

const declarations = (entries: Record<string, string>, prefix = '') =>
  Object.entries(entries).map(([name, value]) => `  ${prefix}${name}: ${value};`).join('\n');

/** Token stylesheet for both variants; installed beside the other theme sheets. */
/** User-selectable accent. Teal is the default and lives in the base tokens. */
export const MERIDIAN_ACCENT_IDS = ['teal', 'indigo', 'graphite', 'plum'] as const;
export type MeridianAccent = (typeof MERIDIAN_ACCENT_IDS)[number];
export const MERIDIAN_ACCENT_LABELS: Record<MeridianAccent, string> = { teal: 'Teal', indigo: 'Indigo', graphite: 'Graphite', plum: 'Plum' };
type AccentTokens = Record<'accent-primary' | 'accent-secondary' | 'accent-hover' | 'accent-active' | 'accent-soft' | 'accent-glow', string>;
/**
 * None of these is green, red, Kite blue or Kite orange, so an accent can never be
 * mistaken for buy/sell, profit/loss or the Kite identity. Each primary is at least
 * 4.5:1 on every Meridian surface, on its own tint, and under inverse text (unit-tested).
 */
export const MERIDIAN_ACCENTS: Record<Exclude<MeridianAccent, 'teal'>, { light: AccentTokens; dark: AccentTokens }> = {
  indigo: {
    light: { 'accent-primary': '#3b4aa8', 'accent-secondary': '#4a5bc0', 'accent-hover': '#313f94', 'accent-active': '#283480', 'accent-soft': '#e6e9f7', 'accent-glow': 'color-mix(in srgb, #3b4aa8 18%, transparent)' },
    dark: { 'accent-primary': '#a9b4f5', 'accent-secondary': '#c0c8f8', 'accent-hover': '#bac3f7', 'accent-active': '#8f9cee', 'accent-soft': '#1e2347', 'accent-glow': 'color-mix(in srgb, #a9b4f5 22%, transparent)' },
  },
  graphite: {
    light: { 'accent-primary': '#3d4a52', 'accent-secondary': '#52626c', 'accent-hover': '#323d44', 'accent-active': '#272f35', 'accent-soft': '#e4e8ea', 'accent-glow': 'color-mix(in srgb, #3d4a52 18%, transparent)' },
    dark: { 'accent-primary': '#b9c6cf', 'accent-secondary': '#cfd9e0', 'accent-hover': '#c9d4dc', 'accent-active': '#a3b3be', 'accent-soft': '#222c33', 'accent-glow': 'color-mix(in srgb, #b9c6cf 22%, transparent)' },
  },
  plum: {
    light: { 'accent-primary': '#8a3278', 'accent-secondary': '#a0408c', 'accent-hover': '#762a66', 'accent-active': '#612155', 'accent-soft': '#f5e6f1', 'accent-glow': 'color-mix(in srgb, #8a3278 18%, transparent)' },
    dark: { 'accent-primary': '#e0a3d3', 'accent-secondary': '#ebbbe1', 'accent-hover': '#e8b3dc', 'accent-active': '#d08cc0', 'accent-soft': '#3a1f35', 'accent-glow': 'color-mix(in srgb, #e0a3d3 22%, transparent)' },
  },
};
/**
 * Opt-in "Higher contrast" trading colours (Settings > Meridian > Trading colours). Classic keeps
 * Kite's own shades, several of which are under 4.5:1 as text on white (red 3.9, orange 3.2,
 * blue 4.1). This keeps each hue (red stays red, blue stays blue, orange stays orange) and only
 * deepens it on light surfaces or lifts it on dark ones, including the Kite brand orange when it is
 * used as text. Off by default; chart canvases and the brand's fills (`--k-brand-fill`) are not affected. Each value is at least 4.5:1 on every Meridian surface and status tint (unit-tested).
 */
/** One deep orange for every orange token in the option, so a change is made in one place. */
const DEEP_ORANGE = '#b53c0a';
export const MERIDIAN_TRADING_CONTRAST = {
  light: {
    ...reds('#c62828'),
    '--k-orange': DEEP_ORANGE,
    // The Kite brand orange is used as TEXT for selected tabs (PCR's OI, Volume, ΔOI) at 3.2:1. Same
    // deeper orange as above; outside KITE the theme's own accent still wins (it is more specific).
    // Brand stays exact Kite orange; contrast mode changes trading/status ink only.
    ...blues('#2a64b8'),
    '--k-green': '#1f7a33',
  },
  dark: {
    ...reds('#f26b67'),
  },
} as const;
export const isMeridianAccent = (id: unknown): id is MeridianAccent => (MERIDIAN_ACCENT_IDS as readonly unknown[]).includes(id);

export function meridianThemeCss(): string {
  const variant = (id: MeridianPreset, tokens: MeridianTokens, isDark: boolean) =>
    `html:root[data-appearance="${id}"] {\n${declarations(tokens, '--')}\n${declarations(aliases(isDark))}\n}`;
  const accent = (id: MeridianPreset, which: 'light' | 'dark') => (Object.keys(MERIDIAN_ACCENTS) as Array<keyof typeof MERIDIAN_ACCENTS>)
    .map(name => `html:root[data-appearance="${id}"][data-meridian-accent="${name}"] {\n${declarations(MERIDIAN_ACCENTS[name][which], '--')}\n}`);
  return [
    variant('meridian', light, false),
    variant('meridian-dark', dark, true),
    ...accent('meridian', 'light'),
    ...accent('meridian-dark', 'dark'),
    ...(['light', 'dark'] as const).map(which => `html:root[data-appearance="${which === 'light' ? 'meridian' : 'meridian-dark'}"][data-meridian-trading="contrast"] {\n${declarations(MERIDIAN_TRADING_CONTRAST[which])}\n}`),
    ':is(html:root[data-appearance="meridian"], html:root[data-appearance="meridian-dark"])'
      + ':not([data-workspace="kite"]):not([data-workspace="tv"]):not([data-workspace="radio"]) {\n'
      + `${declarations(MERIDIAN_CHROME_ACCENT)}\n  --sdl-accent: var(--k-brand-fill);\n}`,
  ].join('\n');
}
