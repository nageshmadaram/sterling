import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

/** Static CSS/layout contract; behavioral auth tests mount the actual React AccountCard. */
const sdlCss = readFileSync(new URL('../src/sdl/tokens.css', import.meta.url), 'utf8');
const globalCss = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8');
const compactCss = readFileSync(new URL('../src/components/kite/BrokerAccountCompact.css', import.meta.url), 'utf8');
const html = `<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<style>${sdlCss}\n${globalCss}\n${compactCss}</style></head><body style="margin:0">
<main class="account-hub" style="max-width:520px;margin:0 auto;padding:16px">
<div class="bac-card bac-compact">
  <div class="bac-header" role="button" aria-expanded="true" tabindex="0">
    <div class="bac-avatar">KI</div>
    <div class="bac-header-text"><div class="bac-header-name">Kite <span class="bac-badge-active">Active</span></div>
    <div class="bac-header-meta"><span>AA001</span><span class="bac-status-pill is-off">Offline</span></div></div>
    <span class="bac-chevron">⌃</span>
  </div>
  <div class="bac-body">
    <div class="bac-primary">
      <div class="bac-sl-row"><span class="bac-sl">Saved login</span></div>
      <form class="bac-form" id="saved-login" onsubmit="event.preventDefault()">
        <label class="bac-label">Kite user ID <input class="bac-input" autocomplete="off" value="AA001" /></label>
        <label class="bac-label">New password (blank = keep)
          <div class="bac-input-row"><input class="bac-input" type="password" placeholder="New password" aria-label="New Kite password" />
          <button type="button" class="bac-btn bac-btn-icon" aria-label="Show password">◉</button></div>
        </label>
        <label class="bac-label">Repeat password <input class="bac-input" type="password" /></label>
        <div class="bac-row-gap"><button type="submit" class="bac-btn bac-btn-primary">Save login</button><button class="bac-btn" type="button">Cancel</button></div>
      </form>
    </div>
    <details class="bac-manual-alternative"><summary>Use manual login instead</summary>
      <div class="bac-manual-content"><button class="bac-btn bac-btn-secondary">Open Kite ↗</button></div>
    </details>
    <details class="bac-advanced"><summary>Advanced options</summary>
      <div class="bac-advanced-content">
        <details class="bac-disclosure"><summary>Recovery &amp; redirect URL</summary>
          <div class="bac-disclosure-body"><label class="bac-label">Callback URL or request_token
          <div class="bac-input-row"><input class="bac-input" /><button class="bac-btn bac-btn-secondary">Connect</button></div></label></div>
        </details>
        <div class="bac-advanced-keys"><details class="bac-disclosure"><summary>API keys</summary>
          <div class="bac-disclosure-body"><div class="bac-key-grid"><div class="bac-key-row">
            <span class="bac-key-label">API key</span><input class="bac-input" value="••••••••" readonly/><button class="bac-btn bac-btn-icon">◉</button>
          </div></div></div></details></div>
        <div class="bac-footer"><div class="bac-row-gap"><button class="bac-btn">Check session</button></div></div>
      </div>
    </details>
  </div>
</div></main></body></html>`;

test('broker settings stay compact without horizontal overflow on common mobile viewports', async ({ page }) => {
  const viewports: Array<[number, number]> = [
    [320,568],[340,620],[360,640],[375,667],[390,844],[412,915],[430,932],
    [480,800],[600,960],[768,1024],[667,375],[844,390],[360,420],[390,450],
  ];
  for (const [width, height] of viewports) {
    await page.setViewportSize({ width, height });
    await page.setContent(html, { waitUntil: 'domcontentloaded' });
    const measurements = await page.evaluate(() => {
      const card = document.querySelector<HTMLElement>('.bac-compact')!;
      const form = document.querySelector<HTMLElement>('.bac-form')!;
      const input = form.querySelector<HTMLInputElement>('.bac-input')!;
      const controls = [...form.querySelectorAll<HTMLElement>('button,input')];
      const manual = document.querySelector<HTMLDetailsElement>('.bac-manual-alternative')!;
      const advanced = document.querySelector<HTMLDetailsElement>('.bac-advanced')!;
      return {
        width: document.documentElement.scrollWidth,
        cardRight: card.getBoundingClientRect().right,
        formRight: form.getBoundingClientRect().right,
        inputFont: parseFloat(getComputedStyle(input).fontSize),
        tapHeight: Math.min(...controls.map(control => control.getBoundingClientRect().height)),
        manualClosed: !manual.open,
        advancedClosed: !advanced.open,
        cardBorder: getComputedStyle(card).borderTopWidth,
        formBorder: getComputedStyle(form).borderTopWidth,
        primaryBorder: getComputedStyle(document.querySelector('.bac-primary')!).borderTopWidth,
      };
    });
    const scope = `${width}x${height}`;
    expect(measurements.width, scope).toBeLessThanOrEqual(width+1);
    expect(measurements.cardRight, scope).toBeLessThanOrEqual(width+1);
    expect(measurements.formRight, scope).toBeLessThanOrEqual(width+1);
    expect(measurements.tapHeight, scope).toBeGreaterThanOrEqual(44);
    expect(measurements.inputFont, scope).toBeGreaterThanOrEqual(16);
    expect(measurements.manualClosed, scope).toBe(true);
    expect(measurements.advancedClosed, scope).toBe(true);
    expect(measurements.cardBorder, scope).not.toBe('0px');
    expect(measurements.formBorder, scope).toBe('0px');
    expect(measurements.primaryBorder, scope).toBe('0px');
    await page.locator('.bac-advanced > summary').click();
    await expect(page.locator('.bac-advanced')).toHaveAttribute('open', '');
    await page.locator('.bac-advanced .bac-disclosure').first().locator('summary').click();
    const advancedWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(advancedWidth, scope+' expanded advanced').toBeLessThanOrEqual(width+1);
  }
});
