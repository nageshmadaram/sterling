/** Visual regression without credentials, a backend, or broker operations. */
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { themeCss } from '../src/styles/theme';

const login = readFileSync(new URL('../public/login.html', import.meta.url), 'utf8');
const stellar = readFileSync(new URL('../src/styles/stellar.css', import.meta.url), 'utf8');
const globals = readFileSync(new URL('../src/styles/globals.css', import.meta.url), 'utf8');
const product = readFileSync(new URL('../src/styles/product.css', import.meta.url), 'utf8');
const loginURL = 'https://sterling-colors.test/login';

async function mountLogin(page: Page, theme: 'light'|'dark') {
  await page.route('https://sterling-colors.test/**', route => {
    if (new URL(route.request().url()).pathname === '/login') {
      return route.fulfill({ status: 200, contentType: 'text/html', body: login });
    }
    return route.fulfill({ status: 200, contentType: 'application/javascript', body: '' });
  });
  await page.addInitScript(value => localStorage.setItem('sterling_theme', value), theme);
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(loginURL);
}

for (const [mode, bg, ink, hover] of [
  ['light', 'rgb(255, 245, 240)', 'rgb(185, 71, 20)', 'rgb(255, 240, 232)'],
  ['dark', 'rgb(36, 26, 20)', 'rgb(255, 179, 153)', 'rgb(51, 34, 26)'],
] as const) {
  test(`public login/MFA actions use Home-warm colors — ${mode}`, async ({ page }) => {
    await mountLogin(page, mode);
    const continueButton = page.locator('#password-form button.primary');
    await expect(page.locator('#heading')).toHaveText('Sign in');
    await expect(page.locator('#verification-method')).toBeHidden();
    await expect(page.locator('#password-form')).toBeVisible();
    await expect(continueButton).toHaveCSS('background-color', bg);
    await expect(continueButton).toHaveCSS('color', ink);
    await expect(continueButton).toHaveCSS('border-top-color', 'rgb(255, 87, 34)');
    await continueButton.hover();
    await expect(continueButton).toHaveCSS('background-color', hover);
    // Keyboard navigation, not pointer/programmatic focus, must activate :focus-visible.
    await continueButton.focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    await expect(continueButton).toBeFocused();
    await expect(continueButton).toHaveCSS('outline-style', 'solid');
    await continueButton.evaluate((button: HTMLButtonElement) => { button.disabled = true; });
    await expect(continueButton).toBeDisabled();
    await expect(continueButton).not.toHaveCSS('cursor', 'pointer');

    // Presentation-only: expose existing hidden DOM controls without simulating authentication.
    const measured = await page.evaluate(() => {
      const ids = ['setup-link', 'open-existing', 'finish'];
      const buttons = [
        ...ids.map(id => document.getElementById(id)!),
        document.querySelector('#mfa-form button.primary')!,
      ];
      return {
        backgrounds: buttons.map(el => getComputedStyle(el).backgroundColor),
        foregrounds: buttons.map(el => getComputedStyle(el).color),
        pageWidth: document.documentElement.scrollWidth,
        viewportWidth: window.innerWidth,
      };
    });
    // Authenticator launcher is a subdued link, not a competing filled action.
    expect(measured.backgrounds.slice(2)).toEqual([bg,bg]);
    expect(measured.foregrounds).toEqual([ink,ink,ink,ink]);
    expect(measured.pageWidth).toBeLessThanOrEqual(measured.viewportWidth+1);
    // The inactive method is kept for accessible switching, but not displayed.
    // The parent MFA form is still hidden before sign-in; inspect each option's
    // own hidden state rather than visibility inherited from its ancestor.
    await expect(page.locator('#authenticator-method')).toHaveAttribute('hidden', '');
    await expect(page.locator('#recovery-toggle')).not.toHaveAttribute('hidden', '');
  });
}

for (const [mode, bg, ink] of [
  ['light', 'rgb(255, 245, 240)', 'rgb(185, 71, 20)'],
  ['dark', 'rgb(36, 26, 20)', 'rgb(255, 179, 153)'],
] as const) {
  test(`shared account and Stellar primaries use action tokens — ${mode}`, async ({ page }) => {
    const dark = mode === 'dark';
    await page.setContent(`<!doctype html><html data-theme="${mode}" data-appearance="${dark?'stellar-dark':'stellar'}">
    <head><style>${themeCss()}\n${stellar}\n${globals}\n${product}</style></head>
    <body>
      <main class="stellar-app"><button class="st-button st-button-primary">Primary</button></main>
      <div class="account-hub"><button class="bac-btn bac-btn-primary">Save</button></div>
      <div class="sterling-signin"><button class="signin-submit">Continue</button></div>
      <div><button class="profile-primary-action">Apply</button></div>
    </body></html>`);
    for (const selector of ['.st-button-primary','.bac-btn-primary','.signin-submit','.profile-primary-action']) {
      const button = page.locator(selector);
      await expect(button,selector).toHaveCSS('background-color',bg);
      await expect(button,selector).toHaveCSS('color',ink);
    }
  });
}
