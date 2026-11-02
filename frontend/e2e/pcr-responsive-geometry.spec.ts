import { expect, test } from '@playwright/test';
import { PCR_CSS } from '../src/components/kite/pcrCss';

// Isolated browser geometry fixture: no broker access, authentication, network,
// or live-order routes. CSS must match the same responsive rules used by PcrPane.
const tile = (name: string) => [
  '<article class="kp-tile">',
  '<div class="kp-tile-top"><span class="kp-tile-name">' + name + '</span></div>',
  '<div class="kp-tile-hero">',
  '<div class="kp-tile-pcr">1.57</div>',
  '<div class="kp-tile-side"><div class="kp-tile-action ce">Buy CE</div>',
  '<div class="kp-tile-stamp"><span class="kp-tile-time">Slot 15:30 · observed 15:30</span>',
  '<span class="kp-tile-band">extreme positive — longer observation label</span></div></div>',
  '</div>',
  '<div class="kp-split-wrap"><div class="kp-split-lab"><span>Puts 63%</span>',
  '<span>Calls 37%</span></div><div class="kp-split">',
  '<span class="kp-split-put" style="width:63%"></span>',
  '<span class="kp-split-call" style="width:37%"></span></div></div>',
  '<div class="kp-tile-narrative"><h2>Put writing on the bounce</h2>',
  '<p class="kp-sub">PCR climbed with spot higher. The longer explanation must wrap cleanly.',
  '</p></div>',
  '<div class="kp-read-play"><span class="kp-play-tag kp-act ce">Buy CE</span>',
  '<p class="kp-sub">Writers are selling PE into the bounce. Avoid overlapping any other section.</p></div>',
  '<div class="kp-conv">',
  '<div class="kp-conv-cell kp-conv-bias"><div class="lab">Bias</div>',
  '<div class="val text-up">Bullish</div></div>',
  '<div class="kp-conv-cell kp-conv-confidence"><div class="lab">Conviction 93</div>',
  '<div class="kp-bar"><span style="width:93%"></span></div></div>',
  '<div class="kp-conv-cell kp-conv-regime"><div class="lab">Regime</div>',
  '<div class="val">Constructive</div></div></div>',
  '<div class="kp-stats">',
  '<div class="kp-stat"><div class="lab">Δ 15m</div><div class="val">+0.02</div></div>',
  '<div class="kp-stat"><div class="lab">Spot</div><div class="val">23,053.10 +0.51%</div></div>',
  '<div class="kp-stat"><div class="lab">Max pain</div><div class="val">23,000</div></div>',
  '<div class="kp-stat"><div class="lab">Expiry</div>',
  '<div class="val">Monthly · Thursday, 26 November</div></div>',
  '</div></article>',
].join('');

const baseStyle = [
  ':root { --k-bg:#fff; --k-text:#18181b; --k-ink-1:#18181b;',
  '--k-border:#e2e8f0; --k-surface:#f8fafc; --k-surface-hover:#e7eef6;',
  '--k-dim:#64748b; --k-green:#15803d; --k-red:#dc2626;',
  '--k-blue:#2563eb; --k-brand:#2563eb; }',
  ':root[data-theme="dark"] { --k-bg:#131416; --k-text:#f4f4f5;',
  '--k-ink-1:#f4f4f5; --k-border:#33343b; --k-surface:#1f2024;',
  '--k-surface-hover:#2a3038; --k-dim:#a1a1aa;',
  '--k-green:#4ade80; --k-red:#fb7185; --k-blue:#93c5fd; }',
  'html,body {margin:0;padding:0;min-height:100%;font:14px/1.45 Arial,sans-serif;}',
  'main { padding:4px; }',
].join(' ');

for (const theme of ['light', 'dark'] as const) {
  test('PCR cards do not overlap or escape resized docks in ' + theme, async ({ page }) => {
    await page.setViewportSize({width:1500,height:1000});
    await page.setContent(
      '<style>' + baseStyle + PCR_CSS + '</style>' +
      '<main class="kite-pcr"><div class="kp-desk" style="width:1024px">' +
      '<div class="kp-body"><div class="kp-stack"><div class="kp-tiles aligned">' +
      tile('NIFTY 50') + tile('SENSEX — index with a long name') +
      '</div></div></div></div></main>',
    );
    await page.locator('html').evaluate((el,selected) => el.setAttribute('data-theme',selected),theme);
    for (const dockWidth of [240,300,320,390,430,600,790,1024,1440]) {
      await page.locator('.kp-desk').evaluate((el,width) => {
        (el as HTMLElement).style.width = width + 'px';
      },dockWidth);
      const measurements = await page.evaluate(() => {
        const dock = document.querySelector('.kp-desk') as HTMLElement;
        const tiles = document.querySelector('.kp-tiles') as HTMLElement;
        const cards = [...tiles.querySelectorAll('.kp-tile')] as HTMLElement[];
        const box = (el: Element) => el.getBoundingClientRect();
        const sections = [
          '.kp-tile-top','.kp-tile-hero','.kp-split-wrap',
          '.kp-tile-narrative','.kp-read-play','.kp-conv','.kp-stats',
        ];
        const rows = cards.map(card => sections.map(selector => card.querySelector(selector))
          .filter((el): el is Element => el != null).map(box));
        return {
          dockOverflow: dock.scrollWidth-dock.clientWidth,
          tilesOverflow: tiles.scrollWidth-tiles.clientWidth,
          cardOverflow: cards.map(card => card.scrollWidth-card.clientWidth),
          cardBoxes: cards.map(box),
          rowOverlap: rows.map(rects => rects.slice(1).some((rect,i) =>
            rect.top < rects[i].bottom-1)),
          sectionOverhang: cards.map((card,i) => sections.some(selector => {
            const child=card.querySelector(selector);
            if(!child)return false;
            const inner=box(child),outer=box(cards[i]);
            return inner.left < outer.left-1 || inner.right > outer.right+1;
          })),
          playBg: getComputedStyle(cards[0].querySelector('.kp-read-play')!).backgroundColor,
          columns: getComputedStyle(tiles).gridTemplateColumns.split(' ').length,
        };
      });
      expect(measurements.dockOverflow,theme+' dock '+dockWidth).toBeLessThanOrEqual(1);
      expect(measurements.tilesOverflow,theme+' tiles '+dockWidth).toBeLessThanOrEqual(1);
      expect(measurements.cardOverflow.every(v=>v<=1),theme+' cards '+dockWidth).toBe(true);
      expect(measurements.rowOverlap,theme+' vertical sections '+dockWidth).toEqual([false,false]);
      expect(measurements.sectionOverhang,theme+' horizontal sections '+dockWidth).toEqual([false,false]);
      expect(measurements.playBg,theme+' recommendation background '+dockWidth).not.toBe('rgba(0, 0, 0, 0)');
      if(dockWidth<=790)expect(measurements.columns,theme+' narrow '+dockWidth).toBe(1);
      else expect(measurements.columns,theme+' wide '+dockWidth).toBe(2);
    }
  });
}
