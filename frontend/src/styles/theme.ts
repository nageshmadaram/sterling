/**
 * The app's colour tokens, in both themes.
 *
 * ## Semantic compatibility and accessibility
 *
 * Tokens retain separate semantic purposes rather than conflating similarly
 * coloured controls. Light values originally mirrored legacy literals; the
 * 2026-10-30 accessibility audit intentionally darkens light-mode secondary
 * text and the seven accent fills previously below WCAG AA contrast against
 * white. Dark values and token names remain unchanged.
 *
 * ## Reading a token
 *
 * Components should use `k` from `./kiteUI`, which resolves to `var(--k-*)`.
 * Canvas and chart libraries cannot resolve a CSS variable, so they call
 * `readThemeHex()` and re-read it when the theme changes.
 */

export type ThemeName = 'light' | 'dark';

/** `[name, light, dark]`, grouped by role. */
type Token = readonly [name: string, light: string, dark: string];

/** Exact Kite orange; identical in both themes (see ACCENTS). */
const KITE_ORANGE = '#ff5722';
/** Dark base surface, reused as the dark foreground on accent fills. */
const DARK_BASE = '#0f1115';
/** A token whose value does not change between themes. */
const both = (name: string, value: string): Token => [name, value, value];

/**
 * Dark surfaces step up in lightness the way paper steps up in shadow, and the
 * base is a blue-black rather than #000 — pure black against bright numerals
 * haloes badly on the OLED panels these terminals tend to run on.
 */
const SURFACES: readonly Token[] = [
  ['bg', '#ffffff', DARK_BASE],
  ['surface', '#f9f9f9', '#171a21'],
  ['surface-2', '#fafafa', '#161920'],
  ['surface-hover', '#f1f1f1', '#1e222b'],
  ['surface-hover-2', '#f0f0f0', '#1d212a'],
  ['surface-sunken', '#f8fafc', '#12151b'],
  ['surface-sunken-2', '#f7f7f8', '#13161c'],
  ['surface-slate', '#f1f5f9', '#1b1f28'],
  ['surface-warm', '#fff5f0', '#241a14'],
  ['border', '#e0e0e0', '#262b36'],
  ['border-slate', '#e2e8f0', '#282e3a'],
  ['border-2', '#e8e8e8', '#242933'],
  ['border-3', '#ececec', '#232831'],
  ['border-strong', '#dfe1e4', '#333a48'],
  ['border-strong-2', '#dcdcdc', '#323947'],
  ['border-strong-4', '#dedede', '#323947'],
  ['border-strong-3', '#ddd', '#313846'],
  ['border-slate-strong', '#cbd5e1', '#3a4150'],
  ['border-brand', '#e2b6a4', '#8a5c48'],
  ['tint-green', '#e8f5e9', '#15291b'],
  ['tint-amber', '#fff3e0', '#2b2113'],
  ['tint-red', '#ffebee', '#2c1719'],
  ['tint-blue', '#e3f2fd', '#12222e'],
  ['tint-warm', '#ffd7c7', '#3a241a'],
  ['tint-warm-2', '#ffe8dc', '#33221a'],
  ['surface-6', '#f4f4f5', '#191d24'],
  ['surface-7', '#f4f4f4', '#191d24'],
  ['surface-3', '#fbfbfc', '#14171d'],
  ['surface-4', '#f5f5f5', '#1a1e26'],
  ['surface-5', '#fbfbfb', '#14171d'],
  ['hairline', '#f3f3f3', '#20242d'],
  ['hairline-2', '#f2f2f2', '#20242d'],
  ['hairline-3', '#eee', '#222730'],
];

/**
 * Text hierarchy preserves semantic token names; even faint small text must
 * remain readable on white and raised light surfaces (WCAG AA >= 4.5:1).
 * Disabled controls must be distinguished through state, not unreadable text.
 */
const INK: readonly Token[] = [
  ['ink-1', '#333', '#f4f6fa'],
  ['ink-slate-1', '#1e293b', '#eef1f6'],
  ['text', '#444444', '#e6e8ee'],
  ['ink-slate-2', '#334155', '#d6dbe5'],
  ['ink-3', '#555', '#c9cfdb'],
  ['ink-4', '#666', '#bcc3d0'],
  ['ink-5', '#646464', '#aeb6c3'],
  ['ink-6', '#656565', '#a8b0be'],
  ['ink-slate-3', '#5d6b7d', '#98a1b2'],
  ['dim', '#66686a', '#8b93a3'],
  ['dim-2', '#666b6e', '#8b93a3'],
  ['ink-slate-4', '#5e6c80', '#7f8899'],
  ['faint', '#62676d', '#848c99'],
  ['faint-2', '#63696e', '#818997'],
  ['faint-3', '#646a6e', '#7f8794'],
  ['ink-7', '#646668', '#9aa2b0'],
  ['faint-4', '#65686b', '#7d8593'],
  ['faint-5', '#66696c', '#7d8593'],
  ['faint-6', '#666a6d', '#7d8593'],
];

/**
 * Accent hue and brand identity persist across themes. Separate accessible
 * *filled-control* tokens from canonical display colors, so fixing white
 * foreground contrast never silently recolors the Kite orange UI.
 */
const ACCENTS: readonly Token[] = [
  // Preserve the pre-audit blue palette for original Kite decorations,
  // outlines and chart accents. Darker fills below are solely for contrast.
  ['blue', '#4184f3', '#5f9bff'],
  ['blue-kite', '#387ed1', '#5b9ee8'],
  // Explicit identity alias prevents the optional Europe theme from
  // replacing Kite's own blue with its generic navy accent.
  ['kite-blue', '#387ed1', '#5b9ee8'],
  // Used only for normal-size foreground text and white-on-blue controls.
  ['blue-fill', '#245fdb', '#5f9bff'],
  // Near-canonical Kite blue (#387ed1), minimally adjusted for 4.5:1 white-button text.
  ['blue-kite-fill', '#3578c6', '#5b9ee8'],
  ['kite-blue-fill', '#3578c6', '#5b9ee8'],
  ['blue-strong', '#2563eb', '#5b8def'],
  ['blue-vivid', '#2962ff', '#5b85ff'],
  ['red', '#df514c', '#ef5350'],
  // Readable status text on tinted danger surfaces; chart/trade red is unchanged.
  ['danger-ink', '#b91c1c', '#ff8a87'],
  ['red-strong', '#e53935', '#f0605c'],
  ['red-deep', '#dc2626', '#f2554f'],
  ['red-chart', '#f23645', '#ff5a68'],
  ['red-muted', '#cc4444', '#e0706c'],
  ['red-brick', '#c9433e', '#e56a66'],
  ['green', '#277d38', '#4ec96a'],
  ['green-deep', '#2e7d32', '#4fb356'],
  ['green-mint', '#44cc88', '#52d99a'],
  ['emerald', '#059669', '#34d399'],
  ['emerald-2', '#10b981', '#3ddba6'],
  ['amber', '#f5a623', '#ffb547'],
  ['amber-2', '#ff9800', '#ffab2e'],
  ['amber-3', '#995d00', '#ffb03a'],
  ['warn', '#985400', '#f0951f'],
  ['warn-ink', '#8a6100', '#f0b755'],
  ['warn-deep', '#e65100', '#ff8a3d'],
  // Preserve the original Kite orange for visual identity (tabs, outlines,
  // progress and decorative accents). Do not darken the brand just to make
  // white text on an orange-filled button pass WCAG.
  both('orange', KITE_ORANGE),
  both('brand', KITE_ORANGE),
  // Dedicated identity tokens: alternate appearance presets must not convert
  // the Zerodha/Kite orange accent into the preset's generic blue/navy.
  both('kite-orange', KITE_ORANGE),
  // Exact Kite orange on solid controls uses --k-on-brand / --k-on-orange.
  // Dark foregrounds retain contrast without darkening the requested hue.
  both('orange-fill', KITE_ORANGE),
  both('brand-fill', KITE_ORANGE),
  both('kite-orange-fill', KITE_ORANGE),
  both('brand-deep', KITE_ORANGE),
  ['purple', '#9c27b0', '#c07ad4'],
  ['violet', '#7c3aed', '#a78bfa'],
  ['violet-2', '#a371f7', '#b48bff'],
  ['cyan', '#00bcd4', '#22d3ee'],
  // Foreground for anything filled with an accent. It has to flip: the same
  // accents are lightened for dark, and white text on a lightened blue drops
  // to 2.8:1. This is the one token whose dark value is DARKER than its light.
  ['on-accent', '#ffffff', DARK_BASE],
  both('on-orange', DARK_BASE),
  both('on-brand', DARK_BASE),
  // Home-selected warm surface for primary actions. Brand orange stays exact.
  ['action-bg', '#fff5f0', '#241a14'],
  ['action-ink', '#b94714', '#ffb399'],
  both('action-border', KITE_ORANGE),
  ['action-hover', '#fff0e8', '#33221a'],
  ['action-pressed', '#ffece6', '#3a241a'],
  ['red-soft', '#ef6c63', '#f07b74'],
  ['red-500', '#ef4444', '#f2615c'],
  ['red-crimson', '#c62828', '#e0524e'],
  ['red-rose', '#e05260', '#ef6f7b'],
  ['blue-bar', '#3c80ec', '#5f9bff'],
  ['blue-deep', '#1565c0', '#4d94e0'],
  ['orange-bar', '#ff7043', '#ff8a5c'],
  ['green-500', '#22c55e', '#3ed675'],
  ['green-600', '#16a34a', '#2fbe63'],
  ['violet-3', '#aa88ff', '#bb9dff'],
  ['purple-2', '#ab47bc', '#c477d4'],
  ['gold', '#f0c040', '#f5cf63'],
];

export const THEME_TOKENS: readonly Token[] = [...SURFACES, ...INK, ...ACCENTS];

/** `--k-bg`, `--k-ink-1`, … — the name components write against. */
export const cssVar = (name: string) => `var(--k-${name})`;

const block = (selector: string, index: 1 | 2) =>
  `${selector}{\n${THEME_TOKENS.map((t) => `  --k-${t[0]}: ${t[index]};`).join('\n')}\n}`;

/**
 * Light lives on bare `:root`, so a page that never sets `data-theme` still
 * renders — and the dark tokens attach to the two dark shells the app already
 * had (`dark` and `grey`), rather than inventing a third theme name that the
 * outer terminal would not recognise.
 *
 * The Kite panes used to be hardcoded light while the shell around them was
 * dark. That is why the app looked half-themed: these tokens are what let the
 * inside of the terminal follow the switch the outside always had.
 */
export function themeCss(): string {
  return `${block(':root', 1)}\n${block(':root[data-theme="dark"], :root[data-theme="grey"]', 2)}`;
}

/**
 * The literal colour a token currently resolves to.
 *
 * For canvas and chart libraries only: they paint into a bitmap and never see
 * the cascade, so they need the value, and they need to be told to re-read it
 * when the theme changes.
 */
export function readThemeHex(name: string, fallback = '#000000'): string {
  if (typeof document === 'undefined') return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(`--k-${name}`).trim();
  return value || fallback;
}
