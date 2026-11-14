import { afterEach, describe, expect, it } from 'vitest';
import meridianCss from '../meridian.css?raw';
import { THEME_PRESETS, FONTS } from '../../appearance/catalog';
import { applyAppearance, DEFAULT_APPEARANCE } from '../../appearance/store';
import { KITE_NEUTRAL_TOKEN_NAMES, MAGIC_NEUTRAL_ROLES } from '../magicTheme';
import {
  MERIDIAN_CHART_NEUTRALS, MERIDIAN_CHROME_ACCENT, MERIDIAN_DARK_ALIASES, MERIDIAN_DARK_TOKENS,
  MERIDIAN_LIGHT_ALIASES, MERIDIAN_LIGHT_TOKENS, MERIDIAN_STATUS_SURFACES, isActiveMeridianAppearance,
  meridianChartColors, meridianThemeCss, type MeridianTokens,
  MERIDIAN_ACCENTS, MERIDIAN_ACCENT_IDS, isMeridianAccent, MERIDIAN_TRADING_CONTRAST,
} from '../meridianTheme';

const root = () => document.documentElement;

function luminance(hex: string): number {
  const [r, g, b] = hex.slice(1).match(/.{2}/g)!.map(part => {
    const v = parseInt(part, 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return r * 0.2126 + g * 0.7152 + b * 0.0722;
}
const contrast = (a: string, b: string) => {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
};

const PROTECTED = [
  'green', 'green-deep', 'green-500', 'green-600', 'green-mint', 'emerald', 'emerald-2',
  'red', 'red-strong', 'red-deep', 'red-chart', 'red-crimson', 'red-rose', 'red-500',
  'blue', 'blue-fill', 'blue-kite', 'blue-kite-fill', 'kite-blue', 'kite-blue-fill',
  'orange', 'orange-fill', 'kite-orange', 'kite-orange-fill', 'brand-deep',
  'amber', 'amber-2', 'warn', 'warn-ink', 'border-brand',
  'tint-green', 'tint-red', 'tint-amber', 'tint-blue', 'tint-warm', 'tint-warm-2', 'surface-warm',
];

const VARIANTS: Array<['light' | 'dark', MeridianTokens, Record<string, string>]> = [
  ['light', MERIDIAN_LIGHT_TOKENS, MERIDIAN_LIGHT_ALIASES],
  ['dark', MERIDIAN_DARK_TOKENS, MERIDIAN_DARK_ALIASES],
];

afterEach(() => applyAppearance(DEFAULT_APPEARANCE, 'light', 'kite'));

describe('Meridian registration', () => {
  it('registers Meridian and Meridian Dark with valid hex previews', () => {
    expect(THEME_PRESETS.find(p => p.id === 'meridian')).toMatchObject({ name: 'Meridian', dark: false, font: 'meridian' });
    expect(THEME_PRESETS.find(p => p.id === 'meridian-dark')).toMatchObject({ name: 'Meridian Dark', dark: true, font: 'meridian' });
    for (const p of THEME_PRESETS.filter(p => p.id.startsWith('meridian'))) {
      for (const c of [p.bg, p.surface, p.text, p.accent]) expect(c).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });

  it('gives Meridian its own typeface stack with local fallbacks and no font files', () => {
    expect(FONTS.meridian).toContain('system-ui');
    expect(FONTS.meridian).not.toMatch(/^Inter/);
    expect(meridianCss).not.toMatch(/@font-face|url\(/);
  });

  it('uses the same token keys in both variants', () => {
    expect(Object.keys(MERIDIAN_DARK_TOKENS).sort()).toEqual(Object.keys(MERIDIAN_LIGHT_TOKENS).sort());
  });

  it('matches its bases the way Stellar does', () => {
    expect(isActiveMeridianAppearance('meridian', 'light')).toBe(true);
    expect(isActiveMeridianAppearance('meridian', 'dark')).toBe(false);
    expect(isActiveMeridianAppearance('meridian-dark', 'grey')).toBe(true);
    expect(isActiveMeridianAppearance('magic', 'light')).toBe(false);
  });
});

describe('Meridian applies app-wide, gated by its base', () => {
  it.each(['kite', 'home', 'administration', 'tv', 'radio'])('applies in %s', workspace => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian' }, 'light', workspace);
    expect(root().dataset.appearance).toBe('meridian');
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian-dark' }, 'dark', workspace);
    expect(root().dataset.appearance).toBe('meridian-dark');
  });

  it('falls back to default when the variant does not match the base', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian' }, 'dark', 'home');
    expect(root().dataset.appearance).toBe('default');
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian-dark' }, 'light', 'kite');
    expect(root().dataset.appearance).toBe('default');
  });

  it.each(['kite', 'home', 'tv'])('uses the stylesheet, never inline neutrals or accent (%s)', workspace => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian' }, 'light', workspace);
    for (const name of ['--k-bg', '--k-text', '--k-brand', '--k-green', '--k-red', '--bg', '--text-primary', '--brand', '--blue', '--brand-1']) {
      expect(root().style.getPropertyValue(name), name).toBe('');
    }
  });

  it('still honours an explicit custom accent', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian', accent: '#123456' }, 'light', 'home');
    expect(root().style.getPropertyValue('--brand')).toBe('#123456');
  });

  it('sets the app font from the preset', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'meridian' }, 'light', 'home');
    expect(root().style.getPropertyValue('--app-font')).toBe(FONTS.meridian);
  });
});

describe('Meridian token stylesheet', () => {
  const css = meridianThemeCss();

  it('scopes each variant with specificity over data-theme blocks', () => {
    expect(css).toContain('html:root[data-appearance="meridian"] {');
    expect(css).toContain('html:root[data-appearance="meridian-dark"] {');
  });

  it('adopts the accent only outside KITE, TV and Radio', () => {
    expect(css).toContain(':not([data-workspace="kite"]):not([data-workspace="tv"]):not([data-workspace="radio"]) {');
    for (const [name, value] of Object.entries(MERIDIAN_CHROME_ACCENT)) expect(css).toContain(`  ${name}: ${value};`);
  });

  it('never fills with a multi-colour gradient', () => {
    expect(MERIDIAN_CHROME_ACCENT['--brand-grad']).toBe('linear-gradient(var(--accent-primary), var(--accent-primary))');
  });

  it('maps every canonical KITE neutral to a role that exists', () => {
    for (const name of KITE_NEUTRAL_TOKEN_NAMES) {
      expect(MAGIC_NEUTRAL_ROLES, name).toHaveProperty(name);
      expect(MERIDIAN_LIGHT_TOKENS, name).toHaveProperty(MAGIC_NEUTRAL_ROLES[name]);
    }
  });

  it.each(VARIANTS)('%s never aliases trading, identity, status-tint tokens or --accent', (_v, _t, aliases) => {
    for (const name of PROTECTED) expect(Object.keys(aliases), name).not.toContain(`--k-${name}`);
    expect(Object.keys(aliases)).not.toContain('--accent');
    expect(Object.keys(aliases)).not.toContain('--k-brand');
  });

  it.each(VARIANTS)('%s supplies Copilot, SDL and KITE presentation hooks', (_v, _t, aliases) => {
    for (const name of [
      '--st-ui-canvas', '--st-ui-surface', '--st-ui-line', '--st-ui-ink', '--sdl-bg-canvas', '--sdl-text-primary',
      '--kite-europe-option-selected', '--kite-europe-success-bg', '--kite-europe-danger-bg',
      '--kite-europe-product-nrml-bg', '--kite-europe-shadow-lg', '--kite-europe-watchlist-row-hover',
    ]) expect(aliases).toHaveProperty(name);
  });
});

describe('Meridian accessibility (WCAG AA)', () => {
  it.each(VARIANTS)('%s: text and status colours on every surface', (_v, t) => {
    for (const text of ['text-primary', 'text-secondary', 'text-tertiary', 'text-muted', 'success', 'warning', 'danger', 'info', 'accent-primary'] as const) {
      for (const bg of ['bg-base', 'bg-elevated', 'bg-card', 'bg-panel', 'bg-subtle', 'bg-floating'] as const) {
        expect(contrast(t[text], t[bg]), `${text}/${bg}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(contrast(t['text-inverse'], t['accent-primary'])).toBeGreaterThanOrEqual(4.5);
  });

  it.each(VARIANTS)('%s: focus ring meets 3:1 and differs from the selection accent', (_v, t) => {
    for (const bg of ['bg-base', 'bg-elevated', 'bg-card', 'bg-panel', 'bg-subtle'] as const) {
      expect(contrast(t['border-focus'], t[bg]), bg).toBeGreaterThanOrEqual(3);
    }
    expect(t['border-focus']).not.toBe(t['accent-primary']);
  });

  it.each(VARIANTS)('%s: input borders meet 3:1 non-text contrast', (_v, t) => {
    expect(contrast(t['border-strong'], t['bg-elevated'])).toBeGreaterThanOrEqual(3);
  });

  it.each(VARIANTS)('%s: status chips and product badges', (variant, t, a) => {
    const s = MERIDIAN_STATUS_SURFACES[variant];
    for (const [fg, bg] of [[t.success, s.success], [t.warning, s.warning], [t.danger, s.danger], [s.nrmlInk, s.nrmlBg]]) {
      expect(contrast(fg, bg), `${fg}/${bg}`).toBeGreaterThanOrEqual(4.5);
    }
    expect(a['--kite-europe-success-bg']).toBe(s.success);
  });

  it.each(VARIANTS)('%s: neutrals are tinted, never pure grey', (_v, t) => {
    for (const name of ['bg-base', 'bg-subtle', 'border-default', 'text-secondary'] as const) {
      const [r, g, b] = t[name].slice(1).match(/.{2}/g)!.map(x => parseInt(x, 16));
      expect(new Set([r, g, b]).size, name).toBeGreaterThan(1);
    }
  });
});

describe('Meridian chart colours', () => {
  it('are canvas-safe hex neutrals only', () => {
    for (const overrides of Object.values(MERIDIAN_CHART_NEUTRALS)) {
      for (const value of Object.values(overrides)) expect(value).toMatch(/^#[0-9a-f]{6}$/);
      for (const name of ['red', 'green', 'amber', 'orange', 'blue', 'cyan', 'purple']) expect(overrides).not.toHaveProperty(name);
    }
  });

  it('apply only when the preset matches the chart base', () => {
    expect(meridianChartColors('meridian', false)).toBe(MERIDIAN_CHART_NEUTRALS.meridian);
    expect(meridianChartColors('meridian-dark', true)).toBe(MERIDIAN_CHART_NEUTRALS['meridian-dark']);
    expect(meridianChartColors('meridian', true)).toBeUndefined();
    expect(meridianChartColors('magic', false)).toBeUndefined();
  });
});

describe('meridian.css treatment', () => {
  const rules = meridianCss.replace(/\/\*[\s\S]*?\*\//g, '');

  it('keeps KITE top navigation in the Kite brand colour', () => {
    expect(meridianCss).toMatch(/\.kite-topnav > button\[aria-current="page"\]\s*\{[^}]*color: var\(--k-brand\) !important;[^}]*border-bottom: 2px solid var\(--k-brand\) !important/);
  });

  it('never styles trading colours, signal rows or media player documents', () => {
    expect(rules).not.toMatch(/--k-(green|red|blue)\b/);
    expect(rules).not.toMatch(/\b(sb-row|signal-row|order-ticket|iframe|video)\b/);
  });

  it('contains no gradient fills, gradient text, glow or lift', () => {
    expect(rules).not.toMatch(/(linear|radial|conic)-gradient\(/);
    expect(rules).not.toMatch(/background-clip:\s*text|-webkit-text-fill-color/);
    expect(rules).not.toMatch(/translateY\((?!0)/);
    expect(rules).not.toMatch(/box-shadow:[^;]*var\(--accent-glow\)/);
  });

  it('is gated on the Meridian appearance and disables motion for reduced motion', () => {
    const blocks = rules.split('}').map(r => r.trim()).filter(r => r.includes('{'));
    for (const block of blocks) {
      const selector = block.slice(0, block.indexOf('{')).trim();
      if (selector.startsWith('@media') || selector.startsWith('@container') || selector === '.sterling-meridian-glyph') continue;
      expect(selector, selector).toMatch(/\[data-appearance\^?="meridian/);
    }
    expect(meridianCss).toContain('@media (prefers-reduced-motion: reduce)');
    expect(meridianCss).toContain('[data-appearance-motion="off"]');
  });
});

describe('Meridian options', () => {
  const surfaces = ['bg-base', 'bg-elevated', 'bg-card', 'bg-panel', 'bg-subtle', 'bg-floating'] as const;
  const variants = [['light', MERIDIAN_LIGHT_TOKENS], ['dark', MERIDIAN_DARK_TOKENS]] as const;

  it('offers teal first, then three accents that are not teal or each other', () => {
    expect(MERIDIAN_ACCENT_IDS).toEqual(['teal', 'indigo', 'graphite', 'plum']);
    const primaries = Object.values(MERIDIAN_ACCENTS).flatMap(a => [a.light['accent-primary'], a.dark['accent-primary']]);
    expect(new Set(primaries).size).toBe(primaries.length);
    expect(isMeridianAccent('indigo')).toBe(true);
    expect(isMeridianAccent('green')).toBe(false);
  });

  it.each(Object.entries(MERIDIAN_ACCENTS))('%s meets WCAG AA in both variants', (_name, accent) => {
    for (const [variant, base] of variants) {
      const t = accent[variant];
      for (const surface of surfaces) expect(contrast(t['accent-primary'], base[surface]), `${variant} ${surface}`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(t['accent-primary'], t['accent-soft']), `${variant} on its tint`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(base['text-inverse'], t['accent-primary']), `${variant} inverse text`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(base['text-inverse'], t['accent-hover']), `${variant} hover`).toBeGreaterThanOrEqual(4.5);
      expect(t['accent-primary']).not.toBe(base['border-focus']);
    }
  });

  it('emits accent overrides scoped to each variant and omits teal', () => {
    const css = meridianThemeCss();
    for (const name of ['indigo', 'graphite', 'plum']) {
      expect(css).toContain(`html:root[data-appearance="meridian"][data-meridian-accent="${name}"] {`);
      expect(css).toContain(`html:root[data-appearance="meridian-dark"][data-meridian-accent="${name}"] {`);
    }
    expect(css).not.toContain('data-meridian-accent="teal"');
  });

  it('tints follow the active accent instead of a fixed teal', () => {
    expect(MERIDIAN_LIGHT_ALIASES['--kite-europe-watchlist-row-hover']).toContain('var(--accent-primary)');
    expect(MERIDIAN_DARK_ALIASES['--kite-europe-option-muted-overlay']).toContain('var(--accent-primary)');
  });

  it('meridian.css reads density from variables and gates the list layout on the home option', () => {
    expect(meridianCss).toMatch(/\[data-meridian-density="compact"\][^}]*--mr-cell-y: 4px/);
    expect(meridianCss).toMatch(/\[data-meridian-density="roomy"\][^}]*--mr-cell-y: 11px/);
    expect(meridianCss).toContain('padding: var(--mr-cell-y) var(--mr-cell-x) !important');
    const rules = meridianCss.replace(/\/\*[\s\S]*?\*\//g, '');
    const listRules = rules.split('}').filter(r => /\.chooser-workspace-card|\.chooser-options/.test(r));
    expect(listRules.length).toBeGreaterThan(4);
    for (const rule of listRules) expect(rule, rule.trim().slice(0, 80)).toContain(':not([data-meridian-home="cards"])');
  });

  it('narrow ledger rules use a container query, can be switched off, and never target a column that must stay', () => {
    const rules = meridianCss.replace(/\/\*[\s\S]*?\*\//g, '');
    expect(rules).toContain('@container (max-width: 599px)');
    expect(rules).toMatch(/\.st-ledger-scroll \{ container-type: inline-size; \}/);
    const block = rules.slice(rules.indexOf('@container (max-width: 599px)'));
    const closing = block.indexOf('\n}\n');
    const narrow = block.slice(0, closing);
    for (const selector of narrow.split('}').map(r => r.trim()).filter(r => r.includes('{'))) {
      expect(selector, selector.slice(0, 90)).toContain(':not([data-meridian-tables="scroll"])');
    }
    for (const kept of ['inst', 'qty', 'pnl', 'chg', 'type', 'status', 'sel', 'more']) {
      expect(narrow, kept).not.toMatch(new RegExp(`\\[data-col="${kept}"\\][^{]*\\{\\s*display:\\s*none`));
    }
  });

  describe('higher-contrast trading colours', () => {
    const hue = (hex: string): number => {
      const [r, g, b] = hex.slice(1).match(/.{2}/g)!.map(x => parseInt(x, 16) / 255);
      const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
      if (d === 0) return 0;
      const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
      return (h * 60 + 360) % 360;
    };
    // Kite's own shades from theme.ts, light and dark, keyed by token.
    const CLASSIC = {
      light: { '--k-red': '#df514c', '--k-red-strong': '#e53935', '--k-red-deep': '#dc2626', '--k-red-muted': '#cc4444', '--k-red-brick': '#c9433e', '--k-orange': '#ff5722', '--k-brand': '#f06428', '--k-kite-orange': '#f06428', '--k-blue': '#4184f3', '--k-blue-kite': '#387ed1', '--k-kite-blue': '#387ed1', '--k-green': '#277d38' },
      dark: { '--k-red': '#ef5350', '--k-red-strong': '#f0605c', '--k-red-deep': '#f2554f', '--k-red-muted': '#e0706c', '--k-red-brick': '#e56a66' },
    } as const;
    const tints = { light: ['#edf7f1', '#fbe8eb', '#fbeed6', '#e3eef6', '#dff0f1'], dark: ['#12291e', '#33141c', '#2e2412', '#14283a'] } as const;

    it.each(['light', 'dark'] as const)('%s: every override is at least 4.5:1 on every surface and status tint', variant => {
      const base = variant === 'light' ? MERIDIAN_LIGHT_TOKENS : MERIDIAN_DARK_TOKENS;
      const backgrounds = [...surfaces.map(name => base[name]), ...tints[variant]];
      for (const [token, value] of Object.entries(MERIDIAN_TRADING_CONTRAST[variant])) {
        for (const bg of backgrounds) expect(contrast(value, bg), `${token} ${value} on ${bg}`).toBeGreaterThanOrEqual(4.5);
      }
    });

    it.each(['light', 'dark'] as const)('%s: keeps each hue within 12 degrees of the classic shade', variant => {
      for (const [token, value] of Object.entries(MERIDIAN_TRADING_CONTRAST[variant])) {
        const original = CLASSIC[variant][token as keyof (typeof CLASSIC)[typeof variant]];
        expect(original, token).toBeTruthy();
        const diff = Math.abs(hue(value) - hue(original));
        expect(Math.min(diff, 360 - diff), `${token} ${original} -> ${value}`).toBeLessThanOrEqual(12);
      }
    });

    it('overrides only trading and brand-orange text tokens, never fills or neutrals', () => {
      for (const variant of ['light', 'dark'] as const) {
        for (const token of Object.keys(MERIDIAN_TRADING_CONTRAST[variant])) {
          expect(token).toMatch(/^--k-(red|orange|blue|kite-blue|green|brand|kite-orange)$|^--k-(red|orange|blue|kite-blue|green)-/);
          // Fill tokens stay as they are: their text pairs with --k-on-accent and was already tested.
          expect(token).not.toMatch(/fill/);
          expect(token).not.toMatch(/^--k-(bg|surface|border|ink|text)/);
        }
      }
    });

    it('is emitted only for its own variant and only when the option is on', () => {
      const css = meridianThemeCss();
      expect(css).toContain('html:root[data-appearance="meridian"][data-meridian-trading="contrast"] {');
      expect(css).toContain('html:root[data-appearance="meridian-dark"][data-meridian-trading="contrast"] {');
      const light = css.split('html:root[data-appearance="meridian"][data-meridian-trading="contrast"] {')[1].split('}')[0];
      expect(light).toContain('--k-orange: #b53c0a');
      expect(light).not.toContain('#f26b67');
    });

    it('meridian.css changes text only on the Buy and Sell buttons, in dark, when the option is on', () => {
      const rules = meridianCss.replace(/\/\*[\s\S]*?\*\//g, '');
      const rule = rules.split('}').find(r => r.includes('[data-meridian-trading="contrast"]'))!;
      expect(rule).toContain(':root[data-appearance="meridian-dark"][data-meridian-trading="contrast"]');
      expect(rule).toContain('.kite-buy-action');
      expect(rule).toContain('button[title="Sell"]');
      expect(rule).not.toMatch(/\.mw-actions\s*(button)?\s*[,{]/);
    });
  });

  it('gives the Meridian sign-in fields the Meridian focus colour, not the fixed Kite orange', () => {
    const rules = meridianCss.replace(/\/\*[\s\S]*?\*\//g, '');
    const rule = rules.split('}').find(r => r.includes('.sterling-signin'))!;
    expect(rule).toContain('[data-appearance^="meridian"]');
    expect(rule).toContain('outline: 2px solid var(--border-focus) !important');
    expect(rule).not.toMatch(/kite-orange|#f06428|#ed7644/);
  });
});
