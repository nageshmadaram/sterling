import { describe, expect, it } from 'vitest';
import { THEME_TOKENS } from '../theme';
import { EUROPE_ALIASES } from '../europeTheme';
import kiteActions from '../../components/kite/KiteActionButtons.tsx?raw';
import instrumentPane from '../../components/kite/InstrumentPane.tsx?raw';
import watchlist from '../../components/kite/SterlingWatchList.tsx?raw';
import orders from '../../components/kite/OrdersPane.tsx?raw';
import globalsCss from '../globals.css?raw';
import polishCss from '../copilotPolish.css?raw';
import terminalSource from '../../pages/SimpleTerminal.tsx?raw';
import pcrSource from '../../components/kite/pcrCss.ts?raw';
import { EUROPE_TOKENS } from '../europeTheme';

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
  it('pins exact Kite orange and preserves the trading blues', () => {
    expect(token('brand').slice(1)).toEqual(['#ff5722', '#ff5722']);
    expect(token('orange').slice(1)).toEqual(['#ff5722', '#ff5722']);
    expect(token('blue').slice(1)).toEqual(['#4184f3', '#5f9bff']);
    expect(token('blue-kite').slice(1)).toEqual(['#387ed1', '#5b9ee8']);
    expect(EUROPE_ALIASES['--k-brand']).toBe('var(--k-kite-orange)');
    expect(EUROPE_ALIASES['--k-blue-kite']).toBe('var(--k-kite-blue)');
    expect(EUROPE_ALIASES['--k-blue']).toBe('#4184f3');
  });

  it('uses contrast-safe fills instead of turning decorative colors into button colors', () => {
    for (const fill of ['brand-fill', 'blue-kite-fill']) {
      for (const index of [1, 2] as const) {
        expect(contrast(token(fill)[index], token(fill === 'brand-fill' ? 'on-brand' : 'on-accent')[index]), fill).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(globalsCss).toContain('.bac-btn-primary{background:var(--k-action-bg');
    expect(globalsCss).toContain('.bac-badge-active{');
    expect(globalsCss).toContain('background:var(--k-brand-fill,var(--sdl-v3-ff5722));color:var(--k-on-brand)');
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


describe('Kite-wide interactive colour contract', () => {
  it('uses a blue action fill very close to original Kite blue while passing white-text contrast', () => {
    expect(token('blue-kite').slice(1)).toEqual(['#387ed1', '#5b9ee8']);
    expect(token('blue-kite-fill').slice(1)).toEqual(['#3578c6', '#5b9ee8']);
    expect(token('kite-blue-fill').slice(1)).toEqual(['#3578c6', '#5b9ee8']);
    expect(contrast('#3578c6', '#ffffff')).toBeGreaterThanOrEqual(4.5);
    expect(EUROPE_TOKENS['accent-primary']).toBe('#3578c6');
    expect(contrast(EUROPE_TOKENS['accent-primary'], '#ffffff')).toBeGreaterThanOrEqual(4.5);
  });

  it('rebinds legacy blue and gradient aliases inside Kite only', () => {
    expect(polishCss).toContain('.workspace-shell.is-kite {\n  --k-blue: var(--k-blue-kite);');
    expect(polishCss).toContain('--k-blue-fill: var(--k-blue-kite-fill);');
    expect(polishCss).toContain('--brand-1: var(--k-kite-orange);');
    expect(polishCss).toContain('--brand-2: var(--k-blue-kite);');
    expect(polishCss).toContain('--brand-3: var(--k-green);');
    expect(polishCss).not.toContain('.workspace-shell.is-tv {\n  --k-blue');
  });

  it('shows bright orange on selected Dashboard, PCR, More, and secondary tabs', () => {
    expect(terminalSource).toContain("color: kiteNav === item.id ? (enhanced ? 'var(--k-brand-fill)' : 'var(--k-brand)')");
    expect(terminalSource).toContain("borderBottom: kiteNav === item.id ? '2px solid var(--k-brand)'");
    expect(polishCss).toContain('border-bottom: 2px solid var(--k-brand) !important;');
    expect(polishCss).not.toContain('color: var(--k-brand-fill) !important;');
    expect(pcrSource).toContain('.kp-tabs button[data-on="true"]{background:transparent;color:var(--k-brand);');
    expect(pcrSource).not.toContain('color:var(--k-brand-fill)');
  });
});
