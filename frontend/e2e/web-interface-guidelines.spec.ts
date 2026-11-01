import { expect, test } from '@playwright/test';
import { fileURLToPath } from 'node:url';

const css = fileURLToPath(new URL('../src/styles/webInterfaceGuidelines.css', import.meta.url));
const reducedMotion = fileURLToPath(new URL('../src/styles/performanceOverrides.css', import.meta.url));

test.beforeEach(async ({ page }) => {
  await page.setContent(`
    <style>
      :root { --k-bg: #fff; --k-text: #17202b; --k-brand: #1a73e8; }
      .workspace-shell { font-size: 12px; }
    </style>
    <div class="workspace-shell">
      <header class="workspace-header">
        <button type="button">Open Workspace</button>
      </header>
      <main><h1>Workspace</h1>
        <label for="symbol">Search symbols</label>
        <input id="symbol" name="symbol" value="" placeholder="Example…" />
        <select aria-label="Exchange"><option>NSE</option></select>
      </main>
    </div>`);
  await page.addStyleTag({ path: css });
});

test('keyboard focus is visible and native zoom is not disabled', async ({ page }) => {
  await page.keyboard.press('Tab');
  const button = page.getByRole('button', { name: 'Open Workspace' });
  await expect(button).toBeFocused();
  const focus = await button.evaluate(el => {
    const style = getComputedStyle(el);
    return { type: style.outlineStyle, width: parseFloat(style.outlineWidth) };
  });
  expect(focus.type).not.toBe('none');
  expect(focus.width).toBeGreaterThanOrEqual(2);
  const viewport = await page.evaluate(() => document.querySelector('meta[name="viewport"]')?.getAttribute('content') ?? '');
  expect(viewport).not.toMatch(/user-scalable=no|maximum-scale=1/i);
});

test('mobile text fields keep at least 16px type and touch targets are generous', async ({ page }, testInfo) => {
  const computed = await page.getByRole('textbox', { name: 'Search symbols' }).evaluate(el => parseFloat(getComputedStyle(el).fontSize));
  if (testInfo.project.name === 'mobile-chromium') expect(computed).toBeGreaterThanOrEqual(16);
  const coarse = await page.evaluate(() => matchMedia('(pointer: coarse)').matches);
  if (coarse) {
    const rect = await page.getByRole('button', { name: 'Open Workspace' }).boundingBox();
    expect(rect?.height ?? 0).toBeGreaterThanOrEqual(44);
    expect(rect?.width ?? 0).toBeGreaterThanOrEqual(44);
  }
});

test('reduced-motion preference suppresses interaction transitions', async ({ page }) => {
  await page.addStyleTag({ path: reducedMotion });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const duration = await page.getByRole('button', { name: 'Open Workspace' })
    .evaluate(el => parseFloat(getComputedStyle(el).transitionDuration));
  expect(duration).toBeLessThan(0.001);
});
