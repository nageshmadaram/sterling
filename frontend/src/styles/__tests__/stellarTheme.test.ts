import { afterEach, describe, expect, it } from 'vitest';
import stellarCss from '../stellar.css?raw';
import { MAGIC_NEUTRAL_ROLES } from '../magicTheme';
import mediaBridge from '../../../public/media/color-scheme.js?raw';
import mediaCss from '../../../public/media/color-scheme.css?raw';
import { FONTS, THEME_PRESETS } from '../../appearance/catalog';
import { applyAppearance, DEFAULT_APPEARANCE, validateAppearance } from '../../appearance/store';
import {
  STELLAR_CHART_NEUTRALS, STELLAR_CHROME_ACTION, STELLAR_DARK_TOKENS,
  STELLAR_LIGHT_TOKENS, isStellarPreset, isActiveStellarAppearance, stellarChartColors, stellarThemeCss,
} from '../stellarTheme';

function contrast(a: string, b: string): number {
  const luminance = (hex: string) => {
    const channels = hex.replace('#', '').match(/.{2}/g)!.map(channel => {
      const c = parseInt(channel, 16) / 255;
      return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
    });
    return channels[0] * .2126 + channels[1] * .7152 + channels[2] * .0722;
  };
  const l = luminance(a), r = luminance(b);
  return (Math.max(l, r) + .05) / (Math.min(l, r) + .05);
}

afterEach(() => applyAppearance({...DEFAULT_APPEARANCE,preset:''}, 'light', 'kite'));

describe('Stellar registration and licensing isolation', () => {
  it('registers both original Sterling variants without duplicate preset IDs', () => {
    expect(THEME_PRESETS.find(p => p.id === 'stellar')).toMatchObject({
      name: 'Stellar', family: 'SterlingHQ', dark: false, font: 'stellar',
    });
    expect(THEME_PRESETS.find(p => p.id === 'stellar-dark')).toMatchObject({
      name: 'Stellar Dark', family: 'SterlingHQ', dark: true, font: 'stellar',
    });
    expect(new Set(THEME_PRESETS.map(p => p.id)).size).toBe(THEME_PRESETS.length);
    expect(FONTS.stellar).toContain('-apple-system');
    // The device's own fonts: nothing bundled or fetched.
    expect(FONTS.stellar).toMatch(/^system-ui/);
    expect(FONTS.stellar).not.toMatch(/Inter|SF Pro/);
    expect(stellarCss).not.toMatch(/@font-face|https?:\/\/|url\(/);
  });
  it('defines every shared neutral role consumed through Magic compatibility aliases', () => {
    for (const role of new Set(Object.values(MAGIC_NEUTRAL_ROLES))) {
      expect(Object.prototype.hasOwnProperty.call(STELLAR_LIGHT_TOKENS, role), role).toBe(true);
      expect(Object.prototype.hasOwnProperty.call(STELLAR_DARK_TOKENS, role), role).toBe(true);
    }
  });
  it('has identical token roles in light and dark', () => {
    expect(Object.keys(STELLAR_LIGHT_TOKENS).sort()).toEqual(Object.keys(STELLAR_DARK_TOKENS).sort());
    expect(isStellarPreset('stellar')).toBe(true);
    expect(isStellarPreset('stellar-dark')).toBe(true);
    expect(isStellarPreset('hallmark-stellar')).toBe(false);
  });
  it.each([
    ['light main', STELLAR_LIGHT_TOKENS['text-primary'], STELLAR_LIGHT_TOKENS['bg-base']],
    ['light muted', STELLAR_LIGHT_TOKENS['text-muted'], STELLAR_LIGHT_TOKENS['bg-card']],
    ['light action', STELLAR_LIGHT_TOKENS['text-inverse'], STELLAR_LIGHT_TOKENS['accent-primary']],
    ['dark main', STELLAR_DARK_TOKENS['text-primary'], STELLAR_DARK_TOKENS['bg-base']],
    ['dark muted', STELLAR_DARK_TOKENS['text-muted'], STELLAR_DARK_TOKENS['bg-card']],
    ['dark action', STELLAR_DARK_TOKENS['text-inverse'], STELLAR_DARK_TOKENS['accent-primary']],
  ])('%s foreground pair meets WCAG AA normal text', (_, text, background) => {
    expect(contrast(text, background)).toBeGreaterThanOrEqual(4.5);
  });
  it('meets AA contrast for every text role on canvas, card and inset surfaces', () => {
    for (const tokens of [STELLAR_LIGHT_TOKENS, STELLAR_DARK_TOKENS]) {
      for (const role of ['text-primary','text-secondary','text-tertiary','text-muted','text-disabled'] as const) {
        for (const surface of ['bg-base','bg-card','bg-subtle'] as const) {
          expect(contrast(tokens[role], tokens[surface]), role+'/'+surface).toBeGreaterThanOrEqual(4.5);
        }
      }
    }
  });
  it('pairs custom dark accents with the same foreground used by the accessible fill algorithm', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar-dark', accent: '#7c7c7c' }, 'dark', 'home');
    const fill = document.documentElement.style.getPropertyValue('--k-brand-fill');
    expect(fill).toMatch(/^#[0-9a-f]{6}$/i);
    expect(contrast(fill, '#0f1115')).toBeGreaterThanOrEqual(4.5);
    const generated = stellarThemeCss();
    expect(generated).toContain('--sdl-accent: var(--k-brand-fill)');
    expect(generated).toContain('--sdl-text-on-accent: var(--k-on-brand)');
  });
  it('keeps native financial, status and media controls out of theme-wide recoloring', () => {
    const generated = stellarThemeCss();
    // Shared SDL text-on-accent may change only where Home/Admin bronze is used.
    expect(generated).toContain('--sdl-text-on-accent: var(--k-on-brand)');
    expect(generated).toContain('--sdl-accent: var(--k-brand-fill)');
    expect(generated.indexOf('--sdl-text-on-accent: var(--k-on-brand)'))
      .toBeGreaterThan(generated.indexOf(':not([data-workspace="kite"])'));
    expect(stellarCss).toContain(':is(.appearance-settings,.account-menu) :is(input[type="checkbox"],input[type="radio"],input[type="range"])');
    expect(stellarCss).not.toMatch(/input\[type="range"\],progress\)/);
    expect(stellarCss).not.toContain('input[type="range"],progress');
  });
  it('only overrides neutral chart channels, not financial signal or study colors', () => {
    const allowed = ['bg', 'surface', 'surfaceHover', 'border', 'text', 'dim'];
    expect(Object.keys(STELLAR_CHART_NEUTRALS.stellar).sort()).toEqual(allowed.sort());
    expect(Object.keys(STELLAR_CHART_NEUTRALS['stellar-dark']).sort()).toEqual(allowed.sort());
    expect(stellarChartColors('stellar', false)).toEqual(STELLAR_CHART_NEUTRALS.stellar);
    expect(stellarChartColors('stellar-dark', true)).toEqual(STELLAR_CHART_NEUTRALS['stellar-dark']);
    expect(stellarChartColors('stellar', true)).toBeUndefined();
    expect(stellarChartColors('magic', false)).toBeUndefined();
    for (const [key] of Object.entries(STELLAR_CHROME_ACTION)) {
      expect(key).not.toMatch(/green|red|orange|blue|success|danger|warning|order|execution/i);
    }
  });
});

describe('Stellar application and restoration', () => {
  it.each(['kite', 'home', 'administration', 'tv', 'radio'])('applies both variants to %s only on matching base', workspace => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar' }, 'light', workspace);
    expect(document.documentElement.dataset.appearance).toBe('stellar');
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar-dark' }, 'dark', workspace);
    expect(document.documentElement.dataset.appearance).toBe('stellar-dark');
  });
  it('fails closed for mismatched light/dark variant', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar' }, 'dark');
    expect(document.documentElement.dataset.appearance).toBe('default');
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar-dark' }, 'light');
    expect(document.documentElement.dataset.appearance).toBe('default');
  });
  it('never implicitly mutates original KITE action, financial or broker color tokens', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar' }, 'light', 'kite');
    const root = document.documentElement;
    for (const token of ['--accent', '--k-on-accent', '--k-brand', '--k-kite-orange', '--k-blue-kite', '--k-green', '--k-red']) {
      expect(root.style.getPropertyValue(token)).toBe('');
    }
    expect(root.style.getPropertyValue('--sm-bg')).toBe('#f6f7f6');
  });
  it('clears embedded media tokens and restores classic styles on theme exit', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar-dark' }, 'dark', 'radio');
    expect(document.documentElement.style.getPropertyValue('--sm-surface')).toBe('#141d29');
    expect(document.documentElement.style.getPropertyValue('--text-muted')).toBe('#97a8bd');
    applyAppearance({...DEFAULT_APPEARANCE,preset:''}, 'light', 'radio');
    for (const token of ['--sm-bg', '--sm-surface', '--sm-border', '--text-muted']) {
      expect(document.documentElement.style.getPropertyValue(token)).toBe('');
    }
  });
  it('round-trips validated appearance settings and the existing favourites mechanism', () => {
    const next = validateAppearance({ ...DEFAULT_APPEARANCE, preset: 'stellar-dark', base: 'dark', favorites: ['stellar','stellar-dark'] });
    expect(next).toMatchObject({ preset: 'stellar-dark', base: 'dark', favorites: ['stellar', 'stellar-dark'] });
    // Unknown well-formed ids fall back to the base theme; malformed values are rejected.
    expect(validateAppearance({ ...next, preset: 'not-stellar' }).preset).toBe('');
    expect(() => validateAppearance({ ...next, preset: 'Not Stellar!' })).toThrow();
  });
  it('installs scoped semantic styles and non-Kite action-only aliases', () => {
    const css = stellarThemeCss();
    expect(css).toContain('data-appearance="stellar"');
    expect(css).toContain('data-appearance="stellar-dark"');
    expect(css).toContain(':not([data-workspace="kite"])');
    expect(css).toContain('--k-surface: var(--bg-panel)');
    // --accent is the legacy BUY/profit-green fallback, NOT a generic
    // decorative color. --k-on-accent is paired to canonical Kite fills.
    expect(css).not.toContain('--accent:');
    expect(css).not.toContain('--k-on-accent:');
    expect(css).not.toContain('--k-green:');
    expect(css).not.toContain('--k-red:');
    expect(css).not.toContain('--k-kite-orange:');
    expect(stellarCss).toContain('data-appearance="stellar"');
    expect(stellarCss).toContain('prefers-reduced-motion');
  });
  it('does not override existing warning, invalid or broker form borders', () => {
    // The form surface receives neutral backgrounds, but error borders must
    // come from the existing validation CSS, including replay inputs.
    const webFields = stellarCss.split(':is(input:not([type="checkbox"])')[1]?.split('}')[0];
    expect(webFields).toBeTruthy();
    expect(webFields).not.toMatch(/\bborder-color\s*:/);
    const mediaFields = mediaCss.split('/* Stellar media material')[1]?.split(':is(input:not([type="range"])')[1]?.split('}')[0];
    expect(mediaFields).toBeTruthy();
    expect(mediaFields).not.toMatch(/\bborder-color\s*:/);
    for (const type of ['file','image','submit','button','reset','hidden']) {
      expect(webFields).toContain(`:not([type="${type}"])`);
      expect(mediaFields).toContain(`:not([type="${type}"])`);
    }
  });
  it('does not repaint native volume/seek tracks or selection controls in the media iframe', () => {
    const stellarMedia = mediaCss.split('/* Stellar media material')[1];
    expect(stellarMedia).toBeTruthy();
    for (const type of ['range','checkbox','radio','color','file','image','submit','button','reset','hidden']) {
      expect(stellarMedia).toContain(`input:not([type="range"])`);
      expect(stellarMedia).toContain(`:not([type="${type}"])`);
    }
    expect(stellarMedia).not.toContain(':is(input,select,textarea)');
  });
  it('keeps the embedded-player protocol allowlisted for both Stellar variants', () => {
    expect(mediaBridge).toContain('(?:stellar|sterling-control)(?:-dark)?');
    expect(mediaCss).toContain('[data-material="stellar"]');
    expect(mediaCss).toContain('[data-material="stellar-dark"]');
  });
});


it('uses one active-appearance rule across light, dark and grey compatible bases',()=>{
  expect(isActiveStellarAppearance('stellar','light')).toBe(true);
  expect(isActiveStellarAppearance('stellar-dark','dark')).toBe(true);
  expect(isActiveStellarAppearance('stellar-dark','grey')).toBe(true);
  expect(isActiveStellarAppearance('stellar','dark')).toBe(false);
  expect(isActiveStellarAppearance('stellar-dark','light')).toBe(false);
  expect(isActiveStellarAppearance('magic','dark')).toBe(false);
});
