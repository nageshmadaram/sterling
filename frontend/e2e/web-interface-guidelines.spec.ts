import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mockGuidelinesApp, type GuidelineTheme } from './fixtures/guidelinesApp';
import { serveStellarBuild } from './fixtures/serveStellarBuild';
import { auditVisibleThemeContrast } from './fixtures/themeContrastAudit';

test.beforeEach(async({page,baseURL})=>{if(baseURL&&new URL(baseURL).hostname==='stellar.test')await serveStellarBuild(page);});

for (const width of [390,1440]) for (const theme of ['light', 'dark', 'europe', 'magic','magic-dark','stellar','stellar-dark','meridian','meridian-dark'] as GuidelineTheme[]) {
  for (const route of ['/', '/kite', '/administration', '/tv', '/radio', '/?sterling_login=1']) {
    test(`${theme} ${route} ${width}px: real app landmarks, keyboard, chrome and accessibility`, async ({page}, info) => {
      await page.setViewportSize({width,height:960});
      const login = route.includes('sterling_login');
      await mockGuidelinesApp(page, theme, route === '/administration', login);
      const errors: string[] = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(route);
      if (login) await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();
      else {
        await expect(page.locator('.workspace-shell,.stellar-app')).toBeVisible();
        if (route === '/kite') await expect(page.locator('#sterling-main')).toBeVisible({timeout:30000});
        if (route === '/administration') await expect(page.getByRole('heading',{name:'Administration',exact:true})).toBeVisible();
        if (route === '/tv' || route === '/radio') await expect(page.getByTestId(`sterling-${route.slice(1)}-frame`)).toBeVisible();
      }
      await expect(page.locator('html')).toHaveAttribute('data-startup', 'ready', {timeout:30000});
      const title = login ? 'Sign in' : route === '/kite' ? 'KITE' : route === '/tv' ? 'Space TV' : route === '/radio' ? 'Echo Radio' : route === '/administration' ? 'Administration' : '';
      await expect(page).toHaveTitle(title ? `${title} | SterlingHQ` : 'SterlingHQ');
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
        background: getComputedStyle(document.querySelector('.workspace-shell, .stellar-app, .sterling-signin')!).backgroundColor,
      }));
      expect(chrome.scheme).toBe(theme === 'dark' || theme.endsWith('-dark') ? 'dark' : 'light');
      expect(chrome.meta).toBe(chrome.background);
      if (login && width<700) {
        const size = await page.getByLabel('Username', {exact:true}).evaluate(el => parseFloat(getComputedStyle(el).fontSize));
        expect(size).toBeGreaterThanOrEqual(16);
      }
      const results = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
      await info.attach('axe-results', {body:JSON.stringify(results, null, 2),contentType:'application/json'});
      expect(results.violations.map(({id,nodes}) => ({id,targets:nodes.map(n=>({target:n.target,summary:n.failureSummary,html:n.html}))}))).toEqual([]);
      expect(errors).toEqual([]);
      if(route==='/kite'||route==='/administration')await page.screenshot({path:info.outputPath(`${theme}-${width}-${route.slice(1)}.png`)});
    });
  }
}

test('login validates whitespace, associates errors and recovers keyboard focus', async ({page}) => {
  await mockGuidelinesApp(page, 'light', false, true);
  await page.goto('/?sterling_login=1');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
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
  if(!await dialog.isVisible())await page.getByRole('button',{name:'Menu',exact:true}).click();
  for(let i=0;i<15;i++) await page.keyboard.press('Tab');
  expect(await dialog.evaluate(el=>el.contains(document.activeElement))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(page.getByRole('button',{name:'Menu',exact:true})).toBeFocused();
});

test('terminal filters open, select, scroll and dismiss using the keyboard',async({page})=>{
 await page.setViewportSize({width:1440,height:740});await mockGuidelinesApp(page,'light');
 await page.goto('/kite');await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
 const source=page.getByRole('button',{name:'Log source',exact:true});
 await source.focus();await page.keyboard.press('ArrowDown');
 const list=page.getByRole('listbox',{name:'Log source'});
 await expect(list.getByRole('option',{name:'System',exact:true})).toBeFocused();
 await page.keyboard.press('ArrowDown');await expect(list.getByRole('option',{name:'App',exact:true})).toBeFocused();
 await page.keyboard.press('Enter');await expect(source).toHaveText('App');await expect(source).toBeFocused();
 await page.keyboard.press('ArrowUp');await expect(list.getByRole('option',{name:'App',exact:true})).toBeFocused();
 await page.keyboard.press('End');await expect(list.getByRole('option',{name:'All sources',exact:true})).toBeFocused();
 const bounds=await list.boundingBox();expect(bounds).toBeTruthy();expect(bounds!.y).toBeGreaterThanOrEqual(0);expect(bounds!.y+bounds!.height).toBeLessThanOrEqual(740);
 await page.keyboard.press('Escape');await expect(list).toHaveCount(0);await expect(source).toBeFocused();
 await expect(page.getByRole('option')).toHaveCount(0);
});

for(const theme of ['light','dark'] as const)test(`pane Retry remains readable while refresh settles in ${theme}`,async({page})=>{
 await page.setViewportSize({width:1440,height:960});
 await mockGuidelinesApp(page,theme,false,false,true,{
  sterling_appearance_v1:JSON.stringify({interfaceGuidelines:true,base:theme,preset:'',motion:'calm',background:'plain',corners:'preset',accent:'',favorites:[]}),
 });
 await page.goto('/kite');await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
 const retry=page.getByRole('button',{name:/^Refresh Watchlist\./});await expect(retry).toHaveText('Retry');
 await retry.click();let errorFrames=0;const deadline=Date.now()+8000;
 while(errorFrames<16&&Date.now()<deadline){
  const report=await page.evaluate(auditVisibleThemeContrast);
  expect(report.violations.filter(item=>item.selector.includes('pane-freshness'))).toEqual([]);
  errorFrames=await retry.getAttribute('data-state')==='error'?errorFrames+1:0;
  await page.evaluate(()=>new Promise<void>(resolve=>requestAnimationFrame(()=>resolve())));
 }
 await expect(retry).toHaveText('Retry');expect(errorFrames).toBe(16);
});


test('mobile pane tabs use arrows and keep Status and Replay outside the tablist', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await mockGuidelinesApp(page,'light');
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
  const list=page.getByRole('tablist',{name:'Workspace panes'});
  await expect(list).toBeVisible();
  await expect(list.getByRole('button',{name:'Open replay'})).toHaveCount(0);
  await expect(list.getByRole('button',{name:'Show status'})).toHaveCount(0);
  await expect(page.getByRole('button',{name:'Show status',exact:true})).toBeVisible();
  const tabs=list.getByRole('tab');
  await tabs.first().focus();
  await expect(tabs.first()).toBeFocused();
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
  const kite=page.getByRole('button',{name:'Open Kite',exact:true}).or(page.getByRole('link',{name:'Open Kite',exact:true}));
  await expect(kite).toBeVisible();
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
  await expect(kite).toBeVisible();
  const saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('sterling_appearance_v1')!));
  expect(saved.interfaceGuidelines).toBe(false);
});

test('disabled mode keeps legacy login sizing and submission behavior', async ({page}, info) => {
  await mockGuidelinesApp(page,'light',false,true,false);
  await page.goto('/?sterling_login=1');
  await expect(page.locator('html')).toHaveAttribute('data-interface-guidelines','disabled');
  await expect(page).toHaveTitle('SterlingHQ');
  await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeDisabled();
  if(info.project.name==='mobile-chromium') {
    // The sign-in field is 16 px by product design (product.css), which is also what keeps iOS from
    // zooming into it. "Enhanced interface" defaults to off, so this IS the default sizing; the
    // guidelines rule (max(16px, 1em)) cannot make it larger. Pin the real value so that an
    // accidental change in either direction is caught, instead of asserting an old "under 16" figure.
    const size=await page.getByLabel('Username',{exact:true}).evaluate(el=>parseFloat(getComputedStyle(el).fontSize));
    expect(size).toBe(16);
  }
});


for (const width of [375, 390, 430, 1280, 1440, 1920]) {
  test(`public help and about stay usable without session requests at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 768 ? 844 : 900 });
    await page.addInitScript(() => sessionStorage.setItem('sterling.auth.access', 'public-route-fixture'));
    const sessionReads: string[] = [];
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (path === '/api/v1/auth/me' || path === '/api/v1/auth/preferences') sessionReads.push(path);
    });
    for (const path of ['/about', '/help']) {
      await page.goto(path);
      await expect(page.locator('html')).toHaveAttribute('data-startup', 'ready');
      await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      if (width < 768) {
        for (const link of await page.getByRole('main').getByRole('link').all()) {
          const box = await link.boundingBox();
          expect(box?.height).toBeGreaterThanOrEqual(44);
          expect(box?.width).toBeGreaterThanOrEqual(44);
        }
      }
    }
    expect(sessionReads).toEqual([]);
  });
}
