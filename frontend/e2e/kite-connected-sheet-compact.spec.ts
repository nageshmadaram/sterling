import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

const sdlCss = readFileSync(new URL('../src/sdl/tokens.css', import.meta.url), 'utf8');
const globalCss = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8');
const verifyCss = readFileSync(new URL('../src/components/kite/KiteVerificationLayout.css', import.meta.url), 'utf8');
const compactCss = readFileSync(new URL('../src/components/kite/KiteConnectedSheet.css', import.meta.url), 'utf8');

function fixture(protectedLogout: boolean): string {
  const warning = protectedLogout
    ? `<section class="kite-logout-protected" role="alert" aria-label="Protected Kite logout">
         <strong>Broker position still open</strong>
         <p class="kite-logout-position">Broker-reported position: <code>JUBLFOOD26NOV480CE</code></p>
         <p>Your broker position stays open when you sign out. You can sign out of Sterling now, without disconnecting its Kite monitoring.</p>
         <button class="kite-logout-local-signout">Sign out of Sterling</button>
         <p>You can also disconnect the Kite API while keeping your broker position. Sterling will stop monitoring this account. Existing positions, orders, GTTs and their protection must be managed directly in Kite.</p>
         <label class="kite-logout-acknowledge"><input type="checkbox" aria-label="Acknowledge risk"/><span>I understand Sterling will stop monitoring and managing this Kite account, even though positions remain open.</span></label>
         <button class="kite-logout-explicit-disconnect" disabled>Disconnect Kite anyway</button>
         <div class="kite-logout-recovery-actions"><a href="https://kite.zerodha.com/">Review positions in Kite ↗</a>
           <button>Retry standard logout</button></div><button class="kite-logout-dismiss">Close window · stay connected</button>
       </section>`
    : '';
  return `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
    <style>${sdlCss}\n${globalCss}\n${verifyCss}\n${compactCss}</style></head><body style="margin:0">
    <div class="kite-session-overlay kite-sheet-backdrop" style="position:fixed;inset:0;" role="dialog" aria-modal="true">
      <div class="kite-session-panel kite-sheet-panel" data-compact-connected="true"
           style="--kite-sheet-height:56dvh">
        <button class="kite-sheet-grip" role="slider" aria-valuenow="56"><span></span></button>
        <header class="kite-session-header">
          <div class="kite-session-mark" data-connected="true">✓</div>
          <div><h2>Zerodha Kite Active</h2><p>AA001</p></div>
          <div class="kite-session-header-actions"><button class="kite-session-close">×</button></div>
        </header>
        <div class="kite-session-body">
          <div class="kite-session-summary" data-connected="true">
            <span aria-label="Kite connected">CONNECTED</span>
            <p>Signed in as a Kite user.</p>
          </div>
          <div class="kite-session-account-actions">
            <button>Use another account</button>
            ${protectedLogout ? '' : '<button>Logout of Kite</button>'}
          </div>
          ${warning}
          <details class="kite-session-tools"><summary>Connection diagnostics</summary>
            <div class="egress-address-section"><p>IP verification is unavailable.</p><a href="https://developers.kite.trade/profile">Update Kite IP</a></div>
          </details>
        </div>
      </div>
    </div></body></html>`;
}

for (const protectedLogout of [false, true]) {
  test(`connected Kite sheet remains content-height and edge-to-edge (protected=${protectedLogout})`, async ({ page }) => {
    const sizes: Array<[number,number]> = [
      [320,568],[340,620],[360,640],[375,667],[390,844],
      [412,915],[430,932],[600,960],[768,1024],[667,375],[844,390],
      [360,420],[390,450],
    ];
    for (const [width,height] of sizes) {
      await page.setViewportSize({width,height});
      await page.setContent(fixture(protectedLogout), {waitUntil:'domcontentloaded'});
      const metrics = await page.evaluate(() => {
        const outer = document.querySelector<HTMLElement>('.kite-session-overlay')!;
        const panel = document.querySelector<HTMLElement>('.kite-session-panel')!;
        const body = document.querySelector<HTMLElement>('.kite-session-body')!;
        const summary = document.querySelector<HTMLElement>('.kite-session-summary')!;
        const actions = document.querySelector<HTMLElement>('.kite-session-account-actions')!;
        const tools = document.querySelector<HTMLDetailsElement>('.kite-session-tools')!;
        const rect = panel.getBoundingClientRect();
        const children = [...body.children].map(child => child.getBoundingClientRect());
        return {
          pageWidth: document.documentElement.scrollWidth,
          backdropRight: outer.getBoundingClientRect().right,
          panelLeft: rect.left,
          panelRight: rect.right,
          panelBottom: rect.bottom,
          panelHeight: rect.height,
          visibleBodyHeight: body.getBoundingClientRect().height,
          bodyScrollHeight: body.scrollHeight,
          toolsClosed: !tools.open,
          summaryGap: actions.getBoundingClientRect().top - summary.getBoundingClientRect().bottom,
          lastChildBottom: children[children.length - 1].bottom,
          bodyBottom: body.getBoundingClientRect().bottom,
          minTapHeight: Math.min(...[...body.querySelectorAll('button')].map(button=>button.getBoundingClientRect().height)),
        };
      });
      const label = `${width}x${height} protected=${protectedLogout}`;
      expect(metrics.pageWidth,label).toBeLessThanOrEqual(width+1);
      expect(metrics.backdropRight,label).toBeGreaterThanOrEqual(width-1);
      expect(metrics.panelLeft,label).toBeGreaterThanOrEqual(-1);
      expect(metrics.panelRight,label).toBeGreaterThanOrEqual(width-1);
      expect(metrics.panelBottom,label).toBeGreaterThanOrEqual(height-2);
      expect(metrics.panelHeight,label).toBeLessThanOrEqual(height);
      expect(metrics.toolsClosed,label).toBe(true);
      expect(metrics.summaryGap,label).toBeLessThanOrEqual(18);
      expect(metrics.minTapHeight,label).toBeGreaterThanOrEqual(42);
      // The flex/grid body must not stretch the children across empty space.
      // Short landscape may scroll; in portrait the connected sheet should be
      // substantially shorter than a full-screen login sheet.
      if (height >= 600 && width <= 430 && !protectedLogout) {
        expect(metrics.panelHeight,label).toBeLessThan(height*0.65);
        expect(metrics.bodyBottom-metrics.lastChildBottom,label).toBeLessThanOrEqual(40);
      }
    }
  });
}
