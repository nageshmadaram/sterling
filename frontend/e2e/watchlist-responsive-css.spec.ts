import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

// Browser-level CSS regression fixture. This checks actual layout metrics under
// Chromium/Firefox/WebKit without logging in or sending any trading requests.
// It complements, but does not replace, an authenticated Sterling UI smoke test.
const responsiveCss = readFileSync(
  new URL('../src/components/kite/watchlistResponsive.css', import.meta.url),
  'utf8',
);

test('watchlist rows keep names and controls separate at dock widths', async ({ page }) => {
  await page.setViewportSize({ width: 740, height: 600 });
  await page.setContent(`
    <style>
      :root { --k-bg:#fff; --k-border:#cbd5e1; --k-surface:#f8fafc; --k-surface-hover:#f1f5f9; }
      * { box-sizing:border-box; }
      body { margin:0; padding:10px; font:12px Arial,sans-serif; }
      .sterling-watchlist { width:100%; height:350px; }
      .mw-item,.sr-item { position:relative; display:flex; height:41px; padding:0 16px; align-items:center; justify-content:space-between; border-bottom:1px solid #ccc; }
      .mw-symbol,.sr-name { display:flex; flex:1; min-width:0; }
      .mw-symbol-label,.sr-name { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
      .mw-prices,.sr-meta { display:flex; gap:4px; flex-shrink:0; }
      .mw-actions,.sr-actions { display:none; position:absolute; right:16px; top:50%; transform:translateY(-50%); }
      .mw-item:hover .mw-actions,.sr-item:hover .sr-actions { display:flex; }
      .mw-item:hover .mw-prices,.sr-item:hover .sr-meta { visibility:hidden; }
      .mw-actions button,.sr-actions button { min-width:24px; height:28px; }
      ${responsiveCss}
    </style>
    <div class="sterling-watchlist">
      <div class="mw-item" id="instrument">
        <div class="mw-symbol"><span class="mw-symbol-label">SENSEX NOV FUT</span></div>
        <div class="mw-actions">
          <button>Buy</button><button>Sell</button><button>Chart</button>
          <button>Delete</button><button>More</button><button>+ Ticker</button><button>Basket</button>
        </div>
        <div class="mw-prices"><span>+32.20</span><span>0.23%</span><span>▲</span><span>82,452.25</span></div>
      </div>
      <div class="sr-item" id="search-result">
        <div class="sr-name">SENSEX NOV FUT</div>
        <div class="sr-meta"><span class="sr-exp">NOV</span><span class="sr-exch">BFO</span></div>
        <div class="sr-actions"><button>Buy</button><button>Sell</button><button>Chart</button><button>Depth</button><button>+ Ticker</button></div>
      </div>
    </div>
  `);

  for (const width of [220, 280, 320, 360, 420, 540, 700]) {
    await page.setViewportSize({ width: width + 20, height: 600 });
    await page.mouse.move(0, 0);

    const visibleByDefault = width <= 540;
    const actions = page.locator('#instrument .mw-actions');
    const searchActions = page.locator('#search-result .sr-actions');
    await expect(actions).toHaveCSS('display', visibleByDefault ? 'flex' : 'none');
    await expect(searchActions).toHaveCSS('display', visibleByDefault ? 'flex' : 'none');
    if (!visibleByDefault) await page.locator('#instrument').hover();
    await expect(actions).toHaveCSS('display', 'flex');

    const measurements = await page.evaluate(() => {
      const container = document.querySelector('.sterling-watchlist')!;
      const row = document.querySelector('#instrument')!;
      const symbol = document.querySelector('.mw-symbol')!;
      const price = document.querySelector('.mw-prices')!;
      const actions = document.querySelector('.mw-actions')!;
      const search = document.querySelector('#search-result')!;
      const searchActions = document.querySelector('.sr-actions')!;
      const rect = (el: Element) => el.getBoundingClientRect();
      return {
        overflow: container.scrollWidth - container.clientWidth,
        rowOverflow: rect(row).right - rect(container).right,
        searchOverflow: rect(search).right - rect(container).right,
        symbolRight: rect(symbol).right,
        priceLeft: rect(price).left,
        nameBottom: rect(symbol).bottom,
        actionsTop: rect(actions).top,
        searchActionsWidth: rect(searchActions).width,
        searchRowWidth: rect(search).width,
      };
    });
    expect(measurements.overflow, `scroll overflow at ${width}px`).toBeLessThanOrEqual(1);
    expect(measurements.rowOverflow, `row exceeds pane at ${width}px`).toBeLessThanOrEqual(1);
    expect(measurements.searchOverflow).toBeLessThanOrEqual(1);
    expect(measurements.priceLeft, `last price overlays symbol at ${width}px`).toBeGreaterThanOrEqual(measurements.symbolRight);
    expect(measurements.actionsTop, `actions overlay symbol at ${width}px`).toBeGreaterThanOrEqual(measurements.nameBottom);
    expect(measurements.searchActionsWidth).toBeLessThanOrEqual(measurements.searchRowWidth);
  }
});
