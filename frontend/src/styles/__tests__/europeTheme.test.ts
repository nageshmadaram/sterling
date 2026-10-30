import { afterEach, describe, expect, it } from 'vitest';
import { THEME_PRESETS } from '../../appearance/catalog';
import { applyAppearance, DEFAULT_APPEARANCE } from '../../appearance/store';
import { EUROPE_ALIASES, EUROPE_TOKENS, europeThemeCss } from '../europeTheme';
import { THEME_TOKENS } from '../theme';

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

afterEach(() => {
  applyAppearance(DEFAULT_APPEARANCE, 'light', 'kite');
});

describe('Europe theme isolation and semantic tokens', () => {
  it('registers a named Europe option without replacing classic themes', () => {
    const p = THEME_PRESETS.find(p => p.id === 'europe');
    expect(p).toMatchObject({ name: 'Europe', dark: false, font: 'inter' });
  });

  it('uses both the KITE workspace and Europe appearance as required CSS gates', () => {
    const css = europeThemeCss();
    expect(css).toContain(':root[data-workspace="kite"][data-appearance="europe"]');
    expect(css).not.toContain('[data-workspace="tv"]');
    expect(css).not.toContain('[data-workspace="radio"]');
    expect(css).toContain('--shadow-lg:');
    expect(css).toContain('--duration-fast:');
    expect(css).toContain('--radius-md:');
  });

  it.each(['tv', 'radio', 'administration', 'home'])('never applies Europe outside KITE (%s)', workspace => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'europe', accent: '#123456', motion: 'expressive', background: 'glow' }, 'light', workspace);
    expect(root().dataset.workspace).toBe(workspace);
    expect(root().dataset.appearance).toBe('default');
    expect(root().style.getPropertyValue('--k-bg')).toBe('');
    expect(root().style.getPropertyValue('--k-brand')).toBe('');
    expect(root().dataset.appearanceMotion).toBe('system');
    expect(root().dataset.appearanceBackground).toBe('plain');
  });

  it('uses the semantic stylesheet rather than unscoped inline overrides in KITE', () => {
    applyAppearance({ ...DEFAULT_APPEARANCE, preset: 'europe' }, 'light', 'kite');
    expect(root().dataset.appearance).toBe('europe');
    expect(root().style.getPropertyValue('--k-bg')).toBe('');
    expect(root().style.getPropertyValue('--k-brand')).toBe('');
    expect(root().style.getPropertyValue('--k-green')).toBe('');
    expect(root().style.getPropertyValue('--k-red')).toBe('');
    applyAppearance(DEFAULT_APPEARANCE, 'light', 'kite');
    expect(root().dataset.appearance).toBe('default');
  });

  it('keeps KITE orange with Europe appearance selected', () => {
    const source = europeThemeCss();
    expect(EUROPE_ALIASES['--k-brand']).toBe('var(--k-kite-orange)');
    expect(EUROPE_ALIASES['--k-brand-fill']).toBe('var(--k-kite-orange-fill)');
    expect(source).toContain('  --k-brand: var(--k-kite-orange);');
    expect(source).toContain('  --k-brand-fill: var(--k-kite-orange-fill);');
    // Europe retains the same trading blue and orange as original Light.
    expect(EUROPE_ALIASES['--k-blue']).toBe('#4184f3');
  });

  it('aligns Europe action buttons with Kite blue without changing trading semantics', () => {
    const css = europeThemeCss();
    expect(EUROPE_ALIASES['--k-blue-kite']).toBe('var(--k-kite-blue)');
    expect(EUROPE_ALIASES['--k-blue-kite-fill']).toBe('var(--k-kite-blue-fill)');
    expect(EUROPE_ALIASES['--k-blue']).toBe('#4184f3');
    expect(EUROPE_ALIASES['--k-blue-fill']).toBe('#245fdb');
    expect(css).toContain('  --k-blue-kite: var(--k-kite-blue);');
    expect(EUROPE_TOKENS['accent-primary']).toBe('#3578c6');
    expect(EUROPE_TOKENS['accent-secondary']).toBe('#387ed1');
  });

  it('retains the exact original Light-theme financial/trading blue, orange and warning tokens', () => {
    const light = new Map(THEME_TOKENS.map(([id, hex]) => [id, hex]));
    expect(EUROPE_ALIASES['--k-blue']).toBe(light.get('blue'));
    expect(EUROPE_ALIASES['--k-blue-fill']).toBe(light.get('blue-fill'));
    expect(EUROPE_ALIASES['--k-brand-deep']).toBe(light.get('brand-deep'));
    expect(EUROPE_ALIASES['--k-warn']).toBe(light.get('warn'));
    expect(EUROPE_ALIASES['--k-warn-ink']).toBe(light.get('warn-ink'));
    expect(EUROPE_ALIASES['--k-border-brand']).toBe(light.get('border-brand'));
    for (const name of ['green', 'green-500', 'green-600', 'red', 'red-strong', 'orange', 'orange-fill', 'brand-fill', 'blue-kite', 'blue-kite-fill']) {
      expect(EUROPE_ALIASES).not.toHaveProperty(`--k-${name}`, expect.stringMatching(/#(?:123960|245a9b)/));
    }
  });

  it('preserves trading meaning: semantic theme never overrides buy/sell colour tokens', () => {
    expect(Object.keys(EUROPE_ALIASES)).not.toContain('--k-green');
    expect(Object.keys(EUROPE_ALIASES)).not.toContain('--k-red');
    expect(Object.keys(EUROPE_ALIASES)).not.toContain('--k-red-strong');
  });

  it('meets WCAG AA normal-text contrast on Europe panels and canvas', () => {
    for (const text of ['text-primary', 'text-secondary', 'text-tertiary', 'text-muted', 'success', 'warning', 'danger', 'info'] as const) {
      for (const background of ['bg-card', 'bg-base', 'bg-panel'] as const) {
        expect(contrast(EUROPE_TOKENS[text], EUROPE_TOKENS[background]), text + '/' + background).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(contrast(EUROPE_TOKENS['text-inverse'], EUROPE_TOKENS['accent-primary'])).toBeGreaterThanOrEqual(4.5);
  });
});
