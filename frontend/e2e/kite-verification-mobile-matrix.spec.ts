/**
 * Broker verification sheet width/height contract (no real Kite credentials,
 * broker calls, trading state, or production snapshots). Exercises the same
 * globals + component CSS that the live React sheet loads. The component
 * hierarchy and app-action order are also asserted by focused Vitest tests.
 */
import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';

const sdlCss = readFileSync(new URL('../src/sdl/tokens.css', import.meta.url), 'utf8');
const globals = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8');
const overrides = readFileSync(new URL('../src/components/kite/KiteVerificationLayout.css', import.meta.url), 'utf8');

const fixture = `<!doctype html><html><head>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<style>${sdlCss}\n${globals}\n${overrides}</style></head><body style="margin:0">
<div class="kite-session-overlay kite-sheet-backdrop" style="position:fixed;inset:0">
  <div class="kite-session-panel kite-sheet-panel" style="--kite-sheet-height:95dvh">
    <button class="kite-sheet-grip" role="slider" aria-label="Kite status window height"><span></span></button>
    <header class="kite-session-header">
      <div class="kite-session-mark">K</div>
      <div><h2>Zerodha Kite Offline with Long Profile Name</h2><p>AA0595</p></div>
      <div class="kite-session-header-actions"><button type="button">⚙</button><button type="button">×</button></div>
    </header>
    <div class="kite-session-body">
      <div class="kite-session-summary"><span>OFFLINE</span><p>Sign in to connect your broker account.</p></div>
      <section class="assisted-login" aria-label="Assisted broker login">
        <div class="account-section-heading"><strong>Broker login</strong><span>Saved credentials</span></div>
        <label>Broker account<select><option>Kite · AA0595</option></select></label>
        <form class="kite-verification-form" aria-label="Enter Kite verification code">
          <strong>Enter your Kite Mobile App Code</strong>
          <p>Use the six-digit code shown in your Kite mobile app.</p>
          <label>Kite Mobile App Code<input type="password" aria-label="Kite Mobile App Code" inputmode="numeric"></label>
          <span class="account-caption">Submits automatically after six digits.</span>
          <div class="kite-verification-shortcuts" role="group" aria-label="Verification app shortcuts">
            <div class="kite-verification-shortcuts__label">Get a verification code</div>
            <div class="kite-verification-shortcuts__actions">
              <a class="kite-verification-app-button" href="#g"><span class="kite-verification-app-button__icon">G</span><span>Open Google Authenticator</span><span class="kite-verification-app-button__arrow">↗</span></a>
              <a class="kite-verification-app-button" href="#k"><span class="kite-verification-app-button__icon">K</span><span>Open Kite</span><span class="kite-verification-app-button__arrow">↗</span></a>
            </div>
            <small class="kite-verification-shortcuts__hint">Switch back to Sterling when you have the code.</small>
          </div>
          <button type="submit">Verify App Code</button>
        </form>
        <div class="assisted-progress">
          <div><strong>Kite login · AA0595</strong></div>
          <details open><summary>Activity</summary><ol><li>Opening Kite</li><li>Waiting for your code</li></ol></details>
          <p role="status">Kite accepted your password. Enter the Mobile App Code.</p>
        </div>
      </section>
    </div>
  </div>
</div></body></html>`;

const viewports: Array<[number, number]> = [
  [320,568], [340,600], [360,640], [375,667], [390,844], [412,915],
  [430,932], [480,800], [600,960], [768,1024], [820,1180], [900,1120],
  [667,375], [844,390], [915,412],
  // Small visual viewports approximate a visible mobile software keyboard.
  [320,380], [360,420], [390,450],
];

test('broker verification has no horizontal overflow at 18 mobile and keyboard viewports', async ({ page }) => {
  for (const [width, height] of viewports) {
    await page.setViewportSize({ width, height });
    await page.setContent(fixture, { waitUntil: 'domcontentloaded' });
    const geometry = await page.evaluate(() => {
      const panel = document.querySelector<HTMLElement>('.kite-session-panel')!;
      const body = document.querySelector<HTMLElement>('.kite-session-body')!;
      const form = document.querySelector<HTMLElement>('.kite-verification-form')!;
      const actions = document.querySelector<HTMLElement>('.kite-verification-shortcuts')!;
      const appButtons = Array.from(document.querySelectorAll<HTMLElement>('.kite-verification-app-button'));
      const verify = form.querySelector<HTMLElement>('button[type="submit"]')!;
      const initial = {
        documentWidth: document.documentElement.scrollWidth,
        panelRight: panel.getBoundingClientRect().right,
        formWidth: form.getBoundingClientRect().width,
        bodyWidth: body.clientWidth,
        actionWidth: actions.getBoundingClientRect().width,
        buttonRight: Math.max(...appButtons.map(button => button.getBoundingClientRect().right)),
        minimumButtonHeight: Math.min(...appButtons.map(button => button.getBoundingClientRect().height)),
        borderWidth: getComputedStyle(form).borderTopWidth,
        bodyOverflow: getComputedStyle(body).overflowY,
        ordered: actions.nextElementSibling === verify,
      };
      verify.scrollIntoView({ block: 'end', behavior: 'instant' });
      const verifyBounds = verify.getBoundingClientRect();
      const bodyBounds = body.getBoundingClientRect();
      return {
        ...initial,
        verifyVisible: verifyBounds.top >= bodyBounds.top - 2 &&
          verifyBounds.bottom <= bodyBounds.bottom + 2,
        verifyRight: verifyBounds.right,
      };
    });
    const context = `at ${width}x${height}`;
    expect(geometry.documentWidth, context).toBeLessThanOrEqual(width + 1);
    expect(geometry.panelRight, context).toBeLessThanOrEqual(width + 1);
    expect(geometry.formWidth, context).toBeLessThanOrEqual(geometry.bodyWidth + 1);
    expect(geometry.actionWidth, context).toBeLessThanOrEqual(geometry.bodyWidth + 1);
    expect(geometry.buttonRight, context).toBeLessThanOrEqual(width + 1);
    expect(geometry.minimumButtonHeight, context).toBeGreaterThanOrEqual(44);
    expect(geometry.verifyRight, context).toBeLessThanOrEqual(width + 1);
    expect(geometry.borderWidth, context).toBe('0px');
    expect(geometry.bodyOverflow, context).toBe('auto');
    expect(geometry.ordered, context).toBe(true);
    expect(geometry.verifyVisible, context).toBe(true);
  }
});
