/**
 * The theme's load-bearing invariants.
 *
 * The migration that introduced these tokens rewrote ~2,000 literal colours.
 * These tests now enforce legibility in BOTH appearance modes rather than
 * pinning historic sub-AA light-mode values as an expected failing list.
 */
import { describe, it, expect } from 'vitest';
import { THEME_TOKENS, themeCss, readThemeHex } from '../theme';
import { k } from '../kiteUI';
import kiteTabSource from '../../components/kite/KiteTab.tsx?raw';

const HEX = /^#[0-9a-f]{3,8}$/;

function luminance(hex: string): number {
  let h = hex.slice(1);
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  const [r, g, b] = [0, 2, 4].map((i) => {
    const v = parseInt(h.slice(i, i + 2), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

describe('theme tokens', () => {
  it('uses the Home-selected palette with accessible primary-action ink', () => {
    const token=(key:string)=>THEME_TOKENS.find(([name])=>name===key)!;
    expect(token('action-bg').slice(1)).toEqual(token('surface-warm').slice(1));
    expect(token('action-border').slice(1)).toEqual(['#ff5722','#ff5722']);
    expect(token('brand').slice(1)).toEqual(['#ff5722','#ff5722']);
    for(const mode of [1,2] as const)
      for(const state of ['action-bg','action-hover','action-pressed'])
        expect(contrast(token('action-ink')[mode],token(state)[mode]),state+' '+mode).toBeGreaterThanOrEqual(4.5);
  });

  it('names every token once', () => {
    const names = THEME_TOKENS.map((t) => t[0]);
    expect(new Set(names).size).toBe(names.length);
  });

  it('gives every token a light and a dark value', () => {
    for (const [name, light, dark] of THEME_TOKENS) {
      expect(light, `${name} light`).toMatch(HEX);
      expect(dark, `${name} dark`).toMatch(HEX);
    }
  });

  it('never maps one light colour to two different dark ones', () => {
    // Two tokens may legitimately share a light value only if they agree in
    // dark — otherwise the same on-screen colour would split in two when the
    // theme flips, which is a redesign, not a translation.
    const byLight = new Map<string, Set<string>>();
    for (const [, light, dark] of THEME_TOKENS) {
      const key = light.toLowerCase();
      if (!byLight.has(key)) byLight.set(key, new Set());
      byLight.get(key)!.add(dark.toLowerCase());
    }
    const split = [...byLight.entries()].filter(([, darks]) => darks.size > 1);
    expect(split.map(([l, d]) => `${l} -> ${[...d].join(', ')}`)).toEqual([]);
  });

  it('retains exact brand identity while adapting other tokens in dark', () => {
    const stable = new Set(['brand','orange','kite-orange','brand-fill','orange-fill','kite-orange-fill','brand-deep','on-brand','on-orange','action-border']);
    const unchanged = THEME_TOKENS.filter(([name, l, d]) => !stable.has(name) && l.toLowerCase() === d.toLowerCase());
    expect(unchanged.map(([n]) => n)).toEqual([]);
  });

  it('keeps every accent legible on the dark surfaces', () => {
    // The dark palette is only worth having if the numbers on it can be read.
    const bg = THEME_TOKENS.find((t) => t[0] === 'bg')![2];
    const surface = THEME_TOKENS.find((t) => t[0] === 'surface')![2];
    // Fills and hairlines are not text and are exempt; on-accent is measured
    // against its accent, not against the page.
    const exempt = /^(bg|surface|border|hairline|tint|on-accent|on-brand|on-orange|action-(bg|hover|pressed)$)/;
    const failures: string[] = [];
    for (const [name, , dark] of THEME_TOKENS) {
      if (exempt.test(name)) continue;
      const worst = Math.min(contrast(dark, bg), contrast(dark, surface));
      if (worst < 4.5) failures.push(`${name} ${dark} = ${worst.toFixed(2)}:1`);
    }
    expect(failures).toEqual([]);
  });

  it('keeps action text readable on every action surface in both themes', () => {
    const token = (name: string) => THEME_TOKENS.find(entry => entry[0] === name)!;
    for (const mode of [1,2] as const) {
      for (const name of ['action-bg','action-hover','action-pressed']) {
        expect(contrast(token('action-ink')[mode],token(name)[mode]),`${name} theme ${mode}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it('preserves the original Kite orange rather than recoloring its active borders', () => {
    const token = (name: string) => THEME_TOKENS.find((entry) => entry[0] === name)!;
    expect(token('brand')[1]).toBe('#ff5722');
    expect(token('orange')[1]).toBe('#ff5722');
    expect(token('brand')[2]).toBe('#ff5722');
    // Dark text retains contrast on the exact requested orange fill.
    expect(contrast(token('brand-fill')[1], token('on-brand')[1])).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token('orange-fill')[1], token('on-orange')[1])).toBeGreaterThanOrEqual(4.5);
  });

  it('preserves the pre-audit light-mode blues rather than darkening borders and labels', () => {
    const token = (name: string) => THEME_TOKENS.find(t => t[0] === name)!;
    expect(token('blue')[1]).toBe('#4184f3');
    expect(token('blue-kite')[1]).toBe('#387ed1');
    expect(token('kite-blue')[1]).toBe('#387ed1');
    expect(token('blue')[2]).toBe('#5f9bff');
    expect(token('blue-kite')[2]).toBe('#5b9ee8');
    expect(token('blue-fill')[1]).toBe('#245fdb');
    expect(token('blue-kite-fill')[1]).toBe('#3578c6');
    expect(token('kite-blue-fill')[1]).toBe('#3578c6');
    expect(contrast(token('blue-fill')[1], token('on-accent')[1])).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token('blue-kite-fill')[1], token('on-accent')[1])).toBeGreaterThanOrEqual(4.5);
  });

  it('inverts on-accent, because the accents lighten for dark', () => {
    const [, light, dark] = THEME_TOKENS.find((t) => t[0] === 'on-accent')!;
    expect(luminance(light)).toBeGreaterThan(0.8);
    expect(luminance(dark)).toBeLessThan(0.05);
  });

  it('reads accent-filled controls in dark', () => {
    // Every accent that a control actually fills with, paired with on-accent.
    const fgDark = THEME_TOKENS.find((t) => t[0] === 'on-accent')![2];
    for (const filled of ['blue-kite-fill', 'blue-fill', 'blue-deep', 'brand-fill', 'orange-fill', 'green', 'violet', 'warn', 'amber-3']) {
      const dark = THEME_TOKENS.find((t) => t[0] === filled)![2];
      expect(contrast(dark, fgDark), `${filled} dark`).toBeGreaterThan(4.5);
    }
  });

  it('keeps light-mode accent fills readable with their paired text', () => {
    // No known-deficit allowlist: newly introduced contrast failures must fail CI.
    const foreground = THEME_TOKENS.find((t) => t[0] === 'on-accent')![1];
    for (const filled of ['blue-kite-fill', 'blue-fill', 'blue-deep', 'brand-fill', 'orange-fill', 'green', 'violet', 'warn', 'amber-3']) {
      const background = THEME_TOKENS.find((t) => t[0] === filled)![1];
      expect(contrast(background, /orange|brand/.test(filled) ? THEME_TOKENS.find(t=>t[0]==='on-orange')![1] : foreground), `${filled} light`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('keeps all text hierarchy tokens readable on common light surfaces', () => {
    // Evaluates normal-size text against the canvas, cards and the common
    // hover/selected background; a pale "muted" label is still text.
    const backgrounds = ['bg', 'surface', 'surface-hover']
      .map((name) => THEME_TOKENS.find((t) => t[0] === name)![1]);
    const names = /^(text|ink-|dim|faint)/;
    for (const [name, light] of THEME_TOKENS.filter(([token]) => names.test(token))) {
      for (const bg of backgrounds) {
        expect(contrast(light, bg), `${name} on ${bg}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });
});

describe('Kite tab visual identity', () => {
  it('keeps active navigation in original Kite orange with the underline', () => {
    expect(kiteTabSource).toContain("borderBottom: active ? '2px solid var(--k-brand)'");
    expect(kiteTabSource).toContain("color: active ? 'var(--k-brand)'");
  });
});

describe('themeCss', () => {
  it('declares every token in both blocks', () => {
    const css = themeCss();
    for (const [name] of THEME_TOKENS) {
      expect(css.match(new RegExp(`--k-${name}:`, 'g'))?.length, name).toBe(2);
    }
  });

  it('lets the dark blocks win on specificity', () => {
    const css = themeCss();
    expect(css.indexOf(':root{')).toBeLessThan(css.indexOf('[data-theme="dark"]'));
    // Both dark shells the app already had, so the Kite panes follow the same
    // switch the outer terminal has always used.
    expect(css).toContain('[data-theme="grey"]');
  });
});

describe('the k token object', () => {
  it('resolves entirely through variables, so nothing is pinned to one theme', () => {
    for (const [key, value] of Object.entries(k)) {
      if (key === 'fontFamily') continue;
      expect(value, key).toMatch(/^var\(--k-[a-z0-9-]+\)$/);
    }
  });

  it('points only at tokens that exist', () => {
    const names = new Set(THEME_TOKENS.map((t) => t[0]));
    for (const [key, value] of Object.entries(k)) {
      if (key === 'fontFamily') continue;
      expect(names, key).toContain(value.replace(/^var\(--k-|\)$/g, ''));
    }
  });
});

describe('readThemeHex', () => {
  it('falls back rather than returning empty when a token is absent', () => {
    // Canvas code paints with whatever this returns; '' would silently draw
    // nothing at all.
    expect(readThemeHex('definitely-not-a-token', '#123456')).toBe('#123456');
  });
});
