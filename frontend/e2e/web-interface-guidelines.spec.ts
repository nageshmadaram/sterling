import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mockGuidelinesApp, type GuidelineTheme } from './fixtures/guidelinesApp';

for (const theme of ['light', 'dark', 'europe', 'magic-dark'] as GuidelineTheme[]) {
  for (const route of ['/', '/kite', '/administration', '/tv', '/radio', '/?sterling_login=1']) {
    test(`${theme} ${route}: real app landmarks, keyboard, chrome and accessibility`, async ({page}, info) => {
      const login = route.includes('sterling_login');
      await mockGuidelinesApp(page, theme, route === '/administration', login);
      const errors: string[] = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(route);
      if (login) await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();
      else {
        await expect(page.locator('.workspace-shell')).toBeVisible();
        if (route === '/kite') await expect(page.locator('#sterling-main')).toBeVisible({timeout:30000});
        if (route === '/administration') await expect(page.getByRole('heading',{name:'Administration',exact:true})).toBeVisible();
        if (route === '/tv' || route === '/radio') await expect(page.getByTestId(`sterling-${route.slice(1)}-frame`)).toBeVisible();
      }
      await expect(page.locator('html')).toHaveAttribute('data-startup', 'ready', {timeout:30000});
      const title = login ? 'Sign in' : route === '/kite' ? 'KITE' : route === '/tv' ? 'Space TV' : route === '/radio' ? 'Echo Radio' : route === '/administration' ? 'Administration' : '';
      await expect(page).toHaveTitle(title ? `${title} | Sterling` : 'Sterling');
      await page.keyboard.press('Tab');
      const skip = page.getByRole('link',{name:'Skip to main content'});
      await expect(skip).toBeFocused();
      await page.keyboard.press('Enter');
      const main = page.getByRole('main').filter({visible:true}).first();
      await expect(main).toBeFocused();
      const viewport = await page.locator('meta[name="viewport"]').getAttribute('content');
      expect(viewport).toContain('initial-scale=1');
      expect(viewport).not.toMatch(/user-scalable=no|maximum-scale=1(?:\D|$)/);
      const chrome = await page.evaluate(() => ({
        meta: document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')!.content,
        scheme: getComputedStyle(document.documentElement).colorScheme,
        background: getComputedStyle(document.querySelector('.workspace-shell, .sterling-signin')!).backgroundColor,
      }));
      expect(chrome.scheme).toBe(theme === 'dark' || theme === 'magic-dark' ? 'dark' : 'light');
      expect(chrome.meta).toBe(chrome.background);
      if (login && info.project.name === 'mobile-chromium') {
        const size = await page.getByLabel('Username', {exact:true}).evaluate(el => parseFloat(getComputedStyle(el).fontSize));
        expect(size).toBeGreaterThanOrEqual(16);
      }
      const results = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
      await info.attach('axe-results', {body:JSON.stringify(results, null, 2),contentType:'application/json'});
      expect(results.violations.map(({id,nodes}) => ({id,targets:nodes.map(n=>({target:n.target,summary:n.failureSummary,html:n.html}))}))).toEqual([]);
      expect(errors).toEqual([]);
    });
  }
}

test('login validates whitespace, associates errors and recovers keyboard focus', async ({page}) => {
  await mockGuidelinesApp(page, 'light', false, true);
  await page.goto('/?sterling_login=1');
  await page.getByLabel('Username',{exact:true}).fill('   ');
  await page.getByLabel('Password',{exact:true}).fill('synthetic-test-password');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByLabel('Username',{exact:true})).toBeFocused();
  await expect(page.getByLabel('Username',{exact:true})).toHaveAttribute('aria-invalid','true');
  await expect(page.getByRole('alert')).toHaveText('Enter your username to sign in.');
  await page.getByLabel('Username',{exact:true}).fill('test-user');
  await page.route('**/api/v1/auth/login', route => route.fulfill({status:401,json:{detail:'Check your username and password.'}}));
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('alert')).toHaveText('Invalid username or password. Check your credentials and try again.');
  await expect(page.getByLabel('Username',{exact:true})).toBeFocused();
});

test('account dialog traps focus, changes appearance and restores its trigger', async ({page}) => {
  await mockGuidelinesApp(page,'light');
  await page.goto('/');
  await page.getByRole('button',{name:'Menu',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'Account and navigation'});
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button',{name:'Dark',exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await expect.poll(()=>page.locator('meta[name="theme-color"]').getAttribute('content')).not.toBe('rgb(255, 255, 255)');
  for(let i=0;i<15;i++) await page.keyboard.press('Tab');
  expect(await dialog.evaluate(el=>el.contains(document.activeElement))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(page.getByRole('button',{name:'Menu',exact:true})).toBeFocused();
});


test('mobile pane tabs use arrows and keep the Replay action outside the tablist', async ({page}, info) => {
  test.skip(info.project.name !== 'mobile-chromium', 'Mobile pane navigation only');
  await mockGuidelinesApp(page,'light');
  await page.goto('/kite');
  const list=page.getByRole('tablist',{name:'Workspace panes'});
  await expect(list).toBeVisible();
  await expect(list.getByRole('button',{name:'Open replay'})).toHaveCount(0);
  const tabs=list.getByRole('tab');
  await tabs.first().focus();
  await page.keyboard.press('ArrowRight');
  await expect(tabs.nth(1)).toBeFocused();
  await expect(tabs.nth(1)).toHaveAttribute('aria-selected','true');
  await page.keyboard.press('Home');
  await expect(tabs.first()).toBeFocused();
  await expect(tabs.first()).toHaveAttribute('aria-selected','true');
});

test('reduced motion and narrow layouts retain usable login controls', async ({page}) => {
  await mockGuidelinesApp(page,'dark',false,true);
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.setViewportSize({width:320,height:740});
  await page.goto('/?sterling_login=1');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
  await expect(page.getByLabel('Username',{exact:true})).not.toBeFocused();
  const measurements=await page.getByRole('button',{name:'Sign in',exact:true}).evaluate(el=>({
    duration:parseFloat(getComputedStyle(el).transitionDuration),
    width:document.documentElement.scrollWidth,viewport:window.innerWidth,
  }));
  expect(measurements.duration).toBeLessThan(0.001);
  expect(measurements.width).toBeLessThanOrEqual(measurements.viewport);
});


test('enhanced interface is opt-in and settings switch applies and removes it immediately', async ({page}) => {
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.goto('/');
  await expect(page.locator('html')).toHaveAttribute('data-interface-guidelines','disabled');
  await expect(page.getByRole('link',{name:'Skip to main content'})).toHaveCount(0);
  await expect(page.getByRole('button',{name:'Open Kite',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Menu',exact:true}).click();
  const toggle=page.getByRole('switch',{name:'Enhanced interface'});
  await expect(toggle).not.toBeChecked();
  const savedOn=page.waitForResponse(response=>response.url().endsWith('/api/v1/auth/preferences')
    && response.request().method()==='PATCH' && response.request().postData()?.includes('interfaceGuidelines'));
  await toggle.check();
  await savedOn;
  await expect(page.locator('html')).toHaveAttribute('data-interface-guidelines','enabled');
  await expect(page.getByRole('link',{name:'Skip to main content',includeHidden:true})).toHaveCount(1);
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-interface-guidelines','enabled');
  await page.getByRole('button',{name:'Menu',exact:true}).click();
  await expect(toggle).toBeChecked();
  await toggle.uncheck();
  await expect(page.locator('html')).toHaveAttribute('data-interface-guidelines','disabled');
  await expect(page.getByRole('link',{name:'Skip to main content'})).toHaveCount(0);
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute('content','#ffffff');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button',{name:'Open Kite',exact:true})).toBeVisible();
  const saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('sterling_appearance_v1')!));
  expect(saved.interfaceGuidelines).toBe(false);
});

test('disabled mode keeps legacy login sizing and submission behavior', async ({page}, info) => {
  await mockGuidelinesApp(page,'light',false,true,false);
  await page.goto('/?sterling_login=1');
  await expect(page.locator('html')).toHaveAttribute('data-interface-guidelines','disabled');
  await expect(page).toHaveTitle('Sterling');
  await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeDisabled();
  if(info.project.name==='mobile-chromium') {
    const size=await page.getByLabel('Username',{exact:true}).evaluate(el=>parseFloat(getComputedStyle(el).fontSize));
    expect(size).toBeLessThan(16);
  }
});
