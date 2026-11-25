import { afterEach, describe, expect, it } from 'vitest';
import magicCss from '../magic.css?raw';
import { THEME_PRESETS } from '../../appearance/catalog';
import { applyAppearance, DEFAULT_APPEARANCE } from '../../appearance/store';
import {
  KITE_NEUTRAL_TOKEN_NAMES, MAGIC_CHART_COLOR_OVERRIDES, MAGIC_CHROME_ACCENT, MAGIC_DARK_ALIASES,
  MAGIC_DARK_TOKENS, MAGIC_LIGHT_ALIASES, MAGIC_LIGHT_TOKENS, MAGIC_NEUTRAL_ROLES, magicChartColors,
  magicThemeCss, type MagicTokens,
} from '../magicTheme';

const root = () => document.documentElement;

function luminance(hex: string): number {
  const channels = hex.slice(1).match(/.{2}/g)!.map(part => {
    const v = parseInt(part, 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}

function contrast(a: string, b: string): number {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

/** Trading, identity and status-tint tokens that Magic must never alias. */
const PROTECTED = [
  'green', 'green-deep', 'green-500', 'green-600', 'green-mint', 'emerald', 'emerald-2',
  'red', 'red-strong', 'red-deep', 'red-chart', 'red-crimson', 'red-rose', 'red-500',
  'blue', 'blue-fill', 'blue-kite', 'blue-kite-fill', 'kite-blue', 'kite-blue-fill',
  'orange', 'orange-fill', 'kite-orange', 'kite-orange-fill', 'brand-deep',
  'amber', 'amber-2', 'warn', 'warn-ink', 'border-brand',
  'tint-green', 'tint-red', 'tint-amber', 'tint-blue', 'tint-warm', 'tint-warm-2', 'surface-warm',
];

const VARIANTS: Array<[string, MagicTokens, Record<string, string>]> = [
  ['magic', MAGIC_LIGHT_TOKENS, MAGIC_LIGHT_ALIASES],
  ['magic-dark', MAGIC_DARK_TOKENS, MAGIC_DARK_ALIASES],
];

afterEach(() => {
  applyAppearance({...DEFAULT_APPEARANCE,preset:''}, 'light', 'kite');
});

describe('Magic theme registration', () => {
  it('registers Magic (light) and Magic Dark presets beside Europe', () => {
    expect(THEME_PRESETS.find(p => p.id === 'magic')).toMatchObject({ name: 'Magic', family: 'SterlingHQ', dark: false });
    expect(THEME_PRESETS.find(p => p.id === 'magic-dark')).toMatchObject({ name: 'Magic Dark', family: 'SterlingHQ', dark: true });
    expect(THEME_PRESETS.find(p => p.id === 'europe')).toBeTruthy();
  });

  it('is the only preset family matched by the magic.css prefix selector', () => {
    expect(THEME_PRESETS.filter(p => p.id.startsWith('magic')).map(p => p.id)).toEqual(['magic', 'magic-dark']);
  });

  it('uses the same token keys in both variants', () => {
    expect(Object.keys(MAGIC_DARK_TOKENS).sort()).toEqual(Object.keys(MAGIC_LIGHT_TOKENS).sort());
  });
});

describe('Magic applies app-wide, gated by its Light/Dark base', () => {
  it.each(['kite', 'home', 'administration', 'tv', 'radio'])('applies Magic in %s', workspace => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic' }, 'light', workspace);
    expect(root().dataset.workspace).toBe(workspace);
    expect(root().dataset.appearance).toBe('magic');
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic-dark' }, 'dark', workspace);
    expect(root().dataset.appearance).toBe('magic-dark');
  });

  it('also applies Magic Dark on the legacy Grey base', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic-dark' }, 'grey', 'home');
    expect(root().dataset.appearance).toBe('magic-dark');
  });

  it('falls back to default when the variant does not match the base', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic' }, 'dark', 'home');
    expect(root().dataset.appearance).toBe('default');
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic-dark' }, 'light', 'kite');
    expect(root().dataset.appearance).toBe('default');
  });

  it.each(['kite', 'home', 'tv'])('uses the stylesheet, never inline neutrals or preset accent (%s)', workspace => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic' }, 'light', workspace);
    for (const name of ['--k-bg', '--k-text', '--k-brand', '--k-green', '--k-red', '--bg', '--text-primary', '--brand', '--blue', '--brand-1']) {
      expect(root().style.getPropertyValue(name), name).toBe('');
    }
    applyAppearance({...DEFAULT_APPEARANCE,preset:''}, 'light', workspace);
    expect(root().dataset.appearance).toBe('default');
  });

  it('keeps motion and backdrop preferences under Magic in every workspace', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic', motion: 'off', background: 'dots' }, 'light', 'radio');
    expect(root().dataset.appearanceMotion).toBe('off');
    expect(root().dataset.appearanceBackground).toBe('dots');
  });

  it('still honours an explicit custom accent', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'magic', accent: '#123456' }, 'light', 'home');
    expect(root().style.getPropertyValue('--brand')).toBe('#123456');
  });

  it('leaves Europe KITE-only', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'europe' }, 'light', 'home');
    expect(root().dataset.appearance).toBe('default');
  });
});

describe('Magic token stylesheet', () => {
  const css = magicThemeCss();

  it('scopes each variant to its appearance with specificity over data-theme blocks', () => {
    expect(css).toContain('html:root[data-appearance="magic"] {');
    expect(css).toContain('html:root[data-appearance="magic-dark"] {');
    expect(css).not.toContain('[data-appearance="europe"]');
    expect(css).not.toMatch(/data-workspace="kite"\]\s*\{/);
  });

  it('switches app chrome to the Magic accent only outside KITE', () => {
    expect(css).toContain(':not([data-workspace="kite"]) {');
    for (const [name, value] of Object.entries(MAGIC_CHROME_ACCENT)) expect(css).toContain(`  ${name}: ${value};`);
  });

  it('maps every canonical KITE neutral to a Magic role', () => {
    expect(KITE_NEUTRAL_TOKEN_NAMES.length).toBeGreaterThan(40);
    for (const name of KITE_NEUTRAL_TOKEN_NAMES) {
      expect(MAGIC_NEUTRAL_ROLES, name).toHaveProperty(name);
      expect(MAGIC_LIGHT_TOKENS, name).toHaveProperty(MAGIC_NEUTRAL_ROLES[name]);
    }
  });

  it.each(VARIANTS)('%s never aliases trading, identity or status-tint tokens', (_id, _tokens, aliases) => {
    for (const name of PROTECTED) expect(Object.keys(aliases), name).not.toContain(`--k-${name}`);
    expect(Object.keys(aliases)).not.toContain('--k-brand');
    expect(Object.keys(aliases)).not.toContain('--k-brand-fill');
  });

  it.each(VARIANTS)('%s re-skins the Copilot design-system roles used outside KITE', (_id, _tokens, aliases) => {
    for (const name of ['--st-ui-canvas', '--st-ui-surface', '--st-ui-line', '--st-ui-ink', '--st-ui-ink-muted']) {
      expect(aliases).toHaveProperty(name);
    }
  });

  it.each(VARIANTS)('%s supplies every KITE presentation hook Europe introduced', (_id, _tokens, aliases) => {
    for (const name of [
      '--kite-europe-option-selected', '--kite-europe-option-strike-bg', '--kite-europe-success-bg',
      '--kite-europe-warning-bg', '--kite-europe-danger-bg', '--kite-europe-product-nrml-bg',
      '--kite-europe-product-mis-bg', '--kite-europe-selected-row', '--kite-europe-terminal-title',
      '--kite-europe-shadow-lg', '--kite-europe-backdrop-soft', '--kite-europe-watchlist-row-hover',
    ]) expect(aliases).toHaveProperty(name);
  });
});

describe('Magic accessibility (WCAG AA)', () => {
  it.each(VARIANTS)('%s: normal text and status colours on every surface', (_id, t) => {
    for (const text of ['text-primary', 'text-secondary', 'text-tertiary', 'text-muted', 'success', 'warning', 'danger', 'info', 'accent-primary', 'gold'] as const) {
      for (const background of ['bg-base', 'bg-elevated', 'bg-card', 'bg-panel', 'bg-subtle', 'bg-floating'] as const) {
        expect(contrast(t[text], t[background]), `${text}/${background}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(contrast(t['text-inverse'], t['accent-primary'])).toBeGreaterThanOrEqual(4.5);
    expect(contrast(t['text-inverse'], t['text-secondary'])).toBeGreaterThanOrEqual(4.5);
  });

  it.each(VARIANTS)('%s: focus ring meets 3:1 non-text contrast', (_id, t) => {
    for (const background of ['bg-base', 'bg-elevated', 'bg-card', 'bg-panel', 'bg-subtle'] as const) {
      expect(contrast(t['border-focus'], t[background]), background).toBeGreaterThanOrEqual(3);
    }
  });

  it.each(VARIANTS)('%s: status chips and product badges', (_id, t, a) => {
    const pairs: Array<[string, string]> = [
      [t.success, a['--kite-europe-success-bg']],
      [t.warning, a['--kite-europe-warning-bg']],
      [t.danger, a['--kite-europe-danger-bg']],
      [a['--kite-europe-product-nrml-ink'], a['--kite-europe-product-nrml-bg']],
    ];
    for (const [fg, bg] of pairs) expect(contrast(fg, bg), `${fg}/${bg}`).toBeGreaterThanOrEqual(4.5);
  });
});

describe('Magic chart colours', () => {
  it('are canvas-safe hex neutrals only; gain/loss and studies stay with the chart palette', () => {
    for (const overrides of Object.values(MAGIC_CHART_COLOR_OVERRIDES)) {
      for (const value of Object.values(overrides)) expect(value).toMatch(/^#[0-9a-f]{6}$/);
      for (const name of ['red', 'green', 'amber', 'orange', 'blue', 'cyan', 'purple']) expect(overrides).not.toHaveProperty(name);
    }
  });

  it('apply only when the preset matches the chart base', () => {
    expect(magicChartColors('magic', false)).toBe(MAGIC_CHART_COLOR_OVERRIDES.magic);
    expect(magicChartColors('magic-dark', true)).toBe(MAGIC_CHART_COLOR_OVERRIDES['magic-dark']);
    expect(magicChartColors('magic', true)).toBeUndefined();
    expect(magicChartColors('magic-dark', false)).toBeUndefined();
    expect(magicChartColors('europe', false)).toBeUndefined();
  });
});

describe('magic.css treatment', () => {
  it('keeps KITE top navigation orange, never the Magic violet', () => {
    expect(magicCss).toMatch(/\.kite-topnav > button\[aria-current="page"\]\s*\{[^}]*color: var\(--k-brand\) !important;[^}]*border-bottom: 2px solid var\(--k-brand\) !important/);
  });

  it('does not restore KITE pane outlines', () => {
    expect(magicCss).toMatch(/\.sterling-workspace-shell \.kw-pane \{[^}]*border: 0 !important;[^}]*box-shadow: none !important;/);
  });

  it('never styles trading colours, signal rows or media player documents', () => {
    const rules = magicCss.replace(/\/\*[\s\S]*?\*\//g, '');
    expect(rules).not.toMatch(/--k-(green|red|blue)\b/);
    expect(rules).not.toMatch(/\b(sb-row|signal-row|order-ticket|iframe|video)\b/);
  });

  it('is gated on the Magic appearance and disables motion for reduced motion', () => {
    const rules = magicCss.replace(/\/\*[\s\S]*?\*\//g, '').split('}').map(rule => rule.trim()).filter(rule => rule.includes('{'));
    for (const rule of rules) {
      const selector = rule.slice(0, rule.indexOf('{')).trim();
      if (selector.startsWith('@media') || selector === '.sterling-magic-glyph') continue;
      expect(selector, selector).toContain('[data-appearance^="magic"]');
    }
    expect(magicCss).toContain('@media (prefers-reduced-motion: reduce)');
    expect(magicCss).toContain('[data-appearance-motion="off"]');
  });
});
