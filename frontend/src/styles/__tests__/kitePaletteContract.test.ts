import { describe, expect, it } from 'vitest';
import { THEME_TOKENS } from '../theme';
import { EUROPE_ALIASES } from '../europeTheme';
import kiteActions from '../../components/kite/KiteActionButtons.tsx?raw';
import instrumentPane from '../../components/kite/InstrumentPane.tsx?raw';
import watchlist from '../../components/kite/SterlingWatchList.tsx?raw';
import orders from '../../components/kite/OrdersPane.tsx?raw';
import globalsCss from '../globals.css?raw';

const token = (name: string) => THEME_TOKENS.find(([key]) => key === name)!;
const luminance = (hex: string) => {
  const [r, g, b] = hex.slice(1).match(/.{2}/g)!.map(part => {
    const value = parseInt(part, 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
  });
  return r * .2126 + g * .7152 + b * .0722;
};
const contrast = (a: string, b: string) => {
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
};

describe('Kite palette identity and semantic consistency', () => {
  it('pins the original brand and trading blues without affecting dark variants', () => {
    expect(token('brand').slice(1)).toEqual(['#f06428', '#ff7a45']);
    expect(token('orange').slice(1)).toEqual(['#ff5722', '#ff7a45']);
    expect(token('blue').slice(1)).toEqual(['#4184f3', '#5f9bff']);
    expect(token('blue-kite').slice(1)).toEqual(['#387ed1', '#5b9ee8']);
    expect(EUROPE_ALIASES['--k-brand']).toBe('var(--k-kite-orange)');
    expect(EUROPE_ALIASES['--k-blue-kite']).toBe('var(--k-kite-blue)');
    expect(EUROPE_ALIASES['--k-blue']).toBe('#4184f3');
  });

  it('uses contrast-safe fills instead of turning decorative colors into button colors', () => {
    for (const fill of ['brand-fill', 'blue-kite-fill']) {
      for (const index of [1, 2] as const) {
        expect(contrast(token(fill)[index], token('on-accent')[index]), fill).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(globalsCss).toContain('.bac-btn-primary{background:var(--k-brand-fill');
    expect(globalsCss).toContain('.bac-badge-active{');
    expect(globalsCss).toContain('background:var(--k-brand-fill,#b94714);color:var(--k-on-accent)');
    expect(globalsCss).not.toContain('background:var(--k-brand,#f15a24);color:#fff');
    expect(globalsCss).not.toContain('background:var(--k-brand,#f15a24);border-color:var(--k-brand,#f15a24);color:#fff');
  });

  it('uses one accessible Kite blue for matching primary trading actions', () => {
    expect(kiteActions).toContain("background: 'var(--k-blue-kite-fill)'");
    expect(watchlist).toContain("background: 'var(--k-blue-kite-fill)'");
    expect(instrumentPane).toContain("background: 'var(--k-blue-kite-fill)'");
    expect(orders).toContain("primaryBtn: { background: 'var(--k-blue-kite-fill)'");
  });
});
