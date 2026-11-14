import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

const sdlCss = readFileSync(new URL('../src/sdl/tokens.css', import.meta.url), 'utf8');
const globals = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8');
const styles = readFileSync(new URL('../src/components/kite/KiteVerificationLayout.css', import.meta.url), 'utf8');

// Static CSS fixture. No real Kite account, broker call or credential is used.
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><style>${sdlCss}\n${globals}\n${styles}</style></head>
<body style="margin:0"><div class="kite-session-overlay kite-sheet-backdrop" style="position:fixed;inset:0">
<div class="kite-session-panel kite-sheet-panel" style="--kite-sheet-height:95dvh">
  <button class="kite-sheet-grip" type="button" aria-label="Resize sheet"><span></span></button>
  <header class="kite-session-header"><div class="kite-session-mark">K</div><div><h2>Zerodha Kite Offline</h2></div><div class="kite-session-header-actions"><button>×</button></div></header>
  <div class="kite-session-body">
    <section class="assisted-login" aria-label="Assisted broker login">
      <div class="assisted-progress"><div><strong>Kite login</strong></div><p role="status">Kite rejected the saved user ID or password. Update the saved Kite login details before trying again.</p></div>
      <div class="kite-rejected-credentials" aria-label="Rejected Kite login recovery">
        <form class="kite-rejected-credentials__form" aria-label="Update rejected Kite login">
          <strong>Update saved Kite login</strong><p>Enter the correct Kite user ID and a new password. This only updates the encrypted copy saved in Sterling.</p>
          <label>Kite user ID<input type="text" value="AA001" aria-label="Recovery Kite user ID" /></label>
          <label>New Kite password<input type="password" aria-label="Recovery new Kite password" /></label>
          <label>Confirm new password<input type="password" aria-label="Recovery confirm Kite password" /></label>
          <div class="kite-rejected-credentials__actions">
            <button type="submit" class="account-primary">Save login details</button>
            <button type="button" class="account-secondary">Cancel</button>
          </div>
        </form>
      </div>
    </section>
  </div>
</div></div></body></html>`;

test('inline rejected-credential recovery fits narrow, landscape, and keyboard viewports', async ({ page }) => {
  const viewports: Array<[number, number]> = [
    [320, 568], [340, 600], [360, 640], [375, 667], [390, 844],
    [412, 915], [430, 932], [600, 960], [768, 1024],
    [667, 375], [844, 390], [360, 420], [390, 450],
  ];
  for (const [width, height] of viewports) {
    await page.setViewportSize({ width, height });
    await page.setContent(html, { waitUntil: 'domcontentloaded' });
    const shape = await page.evaluate(() => {
      const panel = document.querySelector<HTMLElement>('.kite-sheet-panel')!;
      const sheet = document.querySelector<HTMLElement>('.kite-session-body')!;
      const form = document.querySelector<HTMLElement>('.kite-rejected-credentials__form')!;
      const controls = [...form.querySelectorAll<HTMLElement>('input,button')];
      const submit = form.querySelector<HTMLElement>('button[type="submit"]')!;
      submit.scrollIntoView({ block: 'end', behavior: 'instant' });
      const submitBounds = submit.getBoundingClientRect();
      const sheetBounds = sheet.getBoundingClientRect();
      return {
        documentWidth: document.documentElement.scrollWidth,
        panelRight: panel.getBoundingClientRect().right,
        formRight: form.getBoundingClientRect().right,
        formBorder: getComputedStyle(form).borderTopWidth,
        inputWidth: Math.max(...controls.map(element => element.getBoundingClientRect().right)),
        minimumTouchHeight: Math.min(...controls.map(element => element.getBoundingClientRect().height)),
        visibleSubmit: submitBounds.top >= sheetBounds.top - 2 && submitBounds.bottom <= sheetBounds.bottom + 2,
      };
    });
    const label = `${width}x${height}`;
    expect(shape.documentWidth, label).toBeLessThanOrEqual(width + 1);
    expect(shape.panelRight, label).toBeLessThanOrEqual(width + 1);
    expect(shape.formRight, label).toBeLessThanOrEqual(width + 1);
    expect(shape.inputWidth, label).toBeLessThanOrEqual(width + 1);
    expect(shape.formBorder, label).toBe('0px');
    expect(shape.minimumTouchHeight, label).toBeGreaterThanOrEqual(44);
    expect(shape.visibleSubmit, label).toBe(true);
  }
});
