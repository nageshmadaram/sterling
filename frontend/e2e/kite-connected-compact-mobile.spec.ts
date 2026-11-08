import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

// Render the real production CSS files against representative connected-state
// markup. Auth and broker behavior remain covered by the React Vitest suite.
const globals = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8');
const verification = readFileSync(new URL('../src/components/kite/KiteVerificationLayout.css', import.meta.url), 'utf8');
const connected = readFileSync(new URL('../src/components/kite/KiteConnectedSheet.css', import.meta.url), 'utf8');
const styles = [globals, verification, connected].join('\n');

function fixture(blocked: boolean) {
  return `<!doctype html><html><head>
    <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
    <style>${styles}</style></head><body style="margin:0">
    <div class="workspace-underlay" style="height:100vh; background:#ccd5dc">Underlying Sterling application</div>
    <div class="kite-session-overlay kite-sheet-backdrop" data-layout="compact" role="dialog" aria-modal="true" aria-label="Zerodha Kite Status">
      <div class="kite-session-panel kite-sheet-panel" data-layout="compact" style="--kite-sheet-height:95dvh">
        <header class="kite-session-header">
          <div class="kite-session-mark">✓</div>
          <div><h2>Zerodha Kite Active</h2><p>AA001</p></div>
          <div class="kite-session-header-actions">
            <button type="button" class="kite-session-icon-btn" aria-label="Account Settings">⚙</button>
            <button type="button" class="kite-session-close" aria-label="Close broker status">×</button>
          </div>
        </header>
        <div class="kite-session-body">
          <div class="kite-session-summary" data-connected="true">
            <span>CONNECTED</span><p>Signed in to Zerodha Kite.</p>
          </div>
          <div class="kite-session-account-actions kite-connected-actions">
            <button type="button">Switch account</button>
            <button type="button">Log out</button>
          </div>
          ${blocked ? `<section class="kite-logout-blocker" role="alert">
            <strong>Logout blocked — broker exposure must be verified</strong>
            <p>Open broker position: <b>JUBLFOOD26NOV480CE</b></p>
            <p>Sterling is keeping the Kite session available because it cannot prove the account has no live positions, orders or other obligations.</p>
            <p>Review Positions, Orders, GTT and protective orders in Kite. Once verified, select Log out again.</p>
            <div class="kite-logout-blocker__actions">
              <a href="https://kite.zerodha.com/">Review in Kite ↗</a>
              <button type="button">Close window — stay connected</button>
            </div>
          </section>` : ''}
          <details class="kite-connected-diagnostics">
            <summary>Connection diagnostics</summary>
            <div class="kite-connected-diagnostics__body">
              <div class="egress-address-section"><details class="kite-session-disclosure"><summary>IP check is unavailable.</summary></details>
              <a href="https://developers.kite.trade">Update Kite IP</a></div>
            </div>
          </details>
        </div>
      </div>
    </div></body></html>`;
}

test('connected sheet uses its content height, fills phone width and remains scrollable when blocked', async ({ page }) => {
  const sizes: Array<[number,number]> = [
    [320,568],[340,600],[360,640],[375,667],[390,844],
    [412,915],[430,932],[600,960],[768,1024],
    [667,375],[844,390],[915,412],[360,420],[390,450],
  ];
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    for (const blocked of [false,true]) {
      await page.setContent(fixture(blocked), {waitUntil:'domcontentloaded'});
      const info=await page.evaluate(() => {
        const overlay=document.querySelector<HTMLElement>('.kite-session-overlay')!;
        const panel=document.querySelector<HTMLElement>('.kite-session-panel')!;
        const body=panel.querySelector<HTMLElement>('.kite-session-body')!;
        const header=panel.querySelector<HTMLElement>('.kite-session-header')!;
        const buttons=Array.from(panel.querySelectorAll<HTMLElement>('.kite-connected-actions button, .kite-logout-blocker__actions a, .kite-logout-blocker__actions button'));
        const bounds=(el:HTMLElement)=>el.getBoundingClientRect();
        const o=bounds(overlay),p=bounds(panel),h=bounds(header);
        return {
          documentWidth:document.documentElement.scrollWidth,
          overlayLeft:o.left,overlayRight:o.right,
          panelLeft:p.left,panelRight:p.right,panelHeight:p.height,
          panelTop:p.top,panelBottom:p.bottom,
          headerTop:h.top,headerBottom:h.bottom,
          bodyScrollable:body.scrollHeight > body.clientHeight,
          bodyOverflowY:getComputedStyle(body).overflowY,
          summaryOpen:!!panel.querySelector<HTMLDetailsElement>('.kite-connected-diagnostics')?.open,
          minTouch:Math.min(...buttons.map(b=>bounds(b).height)),
        };
      });
      const label=`${width}x${height}, blocked=${blocked}`;
      expect(info.documentWidth,label).toBeLessThanOrEqual(width+1);
      expect(info.overlayLeft,label).toBeGreaterThanOrEqual(-1);
      expect(info.overlayRight,label).toBeGreaterThanOrEqual(width-1);
      expect(info.panelLeft,label).toBeGreaterThanOrEqual(-1);
      expect(info.panelRight,label).toBeLessThanOrEqual(width+1);
      expect(info.panelBottom,label).toBeLessThanOrEqual(height+1);
      expect(info.headerTop,label).toBeGreaterThanOrEqual(-1);
      expect(info.summaryOpen,label).toBe(false);
      expect(info.minTouch,label).toBeGreaterThanOrEqual(44);
      if (width < 900) {
        expect(info.panelLeft,label).toBeLessThanOrEqual(1);
        expect(info.panelRight,label).toBeGreaterThanOrEqual(width-1);
      }
      if (!blocked && height >= 600) {
        expect(info.panelHeight,label).toBeLessThan(height*.75);
      }
      if (info.bodyScrollable) expect(info.bodyOverflowY,label).toBe('auto');
    }
  }
});
