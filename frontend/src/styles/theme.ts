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

import {SURFACES,INK,ACCENTS,type Token} from '../sdl/kitePalette';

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
