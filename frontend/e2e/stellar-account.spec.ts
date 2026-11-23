import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {expect, test, type Page} from '@playwright/test';

import {auditVisibleThemeContrast} from './fixtures/themeContrastAudit';

test.beforeEach(async({page,baseURL})=>{if(baseURL&&new URL(baseURL).hostname==='stellar.test')await serveStellarBuild(page);});

async function accountFixture(page: Page, mode: 'stellar' | 'stellar-dark') {
  const base = mode === 'stellar' ? 'light' : 'dark';
  let profile = {username:'operator',display_name:'Sterling Operator',photo:'',role:'operator',user_id:'stellar-fixture'};
  let preferences: Record<string,string> = {
    sterling_theme:base,
    sterling_theme_default_migrated_v1:'true',
    sterling_appearance_v1:JSON.stringify({base,preset:mode,font:'preset',motion:'off',background:'plain',corners:'preset',accent:'',favorites:[]}),
  };
  await page.addInitScript(values => {
    if (window.top !== window) return;
    for (const [key,value] of Object.entries(values)) if (localStorage.getItem(key) === null) localStorage.setItem(key,value);
    sessionStorage.setItem('sterling.auth.access','stellar-account-fixture');
  }, preferences);
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/v1/auth/preferences' && route.request().method() === 'PATCH') {
      preferences = {...preferences,...route.request().postDataJSON()?.values};
    }
    if (path === '/api/v1/auth/profile' && route.request().method() === 'PATCH') {
      profile = {...profile,...route.request().postDataJSON()};
    }
    const data = path === '/api/v1/auth/me'
      ? {user_id:'stellar-fixture',username:'operator',administrator:false,role:'user',features:{kite:true,radio:true,tv:true},policy_revision:1}
      : path === '/api/v1/auth/profile' ? profile
      : path === '/api/v1/auth/preferences' ? {initialized:true,values:preferences}
      : path === '/api/v1/settings/capabilities' ? {user_id:'stellar-fixture',revision:1,administrator:false,active:true,sections:{}}
      : null;
    return data ? route.fulfill({json:data}) : route.fulfill({status:503,json:{detail:'UI fixture; no live services'}});
  });
  await page.routeWebSocket('**/api/v1/stream/ws**', socket => socket.onMessage(() => {}));
}

for (const mode of ['stellar','stellar-dark'] as const) {
  for (const width of [320,390,1440]) {
    test(`Stellar account ${mode} ${width}px`, async ({page}, info) => {
      await page.setViewportSize({width,height:1000});
      await accountFixture(page,mode);
      await page.goto('/?account=profile&source=acceptance');
      await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
      await expect(page.locator('#sterling-startup')).toBeHidden();
      const dialog = page.getByRole('dialog',{name:'SterlingHQ profile'});
      await expect(dialog).toBeVisible();
      await expect(page.getByLabel('Profile display name')).toHaveValue('Sterling Operator');
      await expect(page.getByRole('heading',{name:'Your profile'})).toBeVisible();
      await expect(page.getByRole('button',{name:'Save profile'})).toBeDisabled();
      await expect(page.getByRole('tablist',{name:'Account settings sections'})).toHaveCount(0);
      const bounds = await page.locator('.profile-panel-redesign').boundingBox();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width + 1);
      const contrast = await page.evaluate(auditVisibleThemeContrast);
      await info.attach('account-contrast',{body:JSON.stringify(contrast,null,2),contentType:'application/json'});
      expect(contrast.violations).toEqual([]);
      await info.attach('account-profile',{body:await page.screenshot(),contentType:'image/png'});

      await page.getByLabel('Profile display name').fill('My Stellar profile');
      await page.getByRole('button',{name:'Close profile'}).click();
      await expect(page.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
      await expect(page.getByRole('button',{name:'Keep editing'})).toBeFocused();
      await page.keyboard.press('Escape');
      await expect(page.getByLabel('Profile display name')).toHaveValue('My Stellar profile');
      await page.getByRole('button',{name:'Save profile'}).click();
      await expect(page.getByText('Profile saved.',{exact:true})).toBeVisible();
      await expect(page.getByRole('button',{name:'Save profile'})).toBeDisabled();
      await page.getByRole('button',{name:'Back to account settings'}).click();
      await page.getByRole('button',{name:'Appearance Studio',exact:true}).click();
      await expect(page.getByRole('button',{name:'Apply Stellar Dark',exact:true})).toBeVisible();
      await expect(page).toHaveURL(/account=appearance/);
      await page.getByRole('button',{name:'Preview Stellar Dark',exact:true}).click();
      await expect(page.getByRole('dialog',{name:'Stellar Dark preview'})).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(dialog).toBeVisible();
      await expect(page.getByRole('button',{name:'Preview Stellar Dark',exact:true})).toBeFocused();
      const overflow = await page.locator('.profile-panel-redesign').evaluate(el => {
        const bounds = el.getBoundingClientRect();
        return {width:el.clientWidth, scrollWidth:el.scrollWidth, offenders:[...el.querySelectorAll('*')].map(node => ({tag:node.tagName, cls:node.className, text:node.textContent?.slice(0,40), right:node.getBoundingClientRect().right})).filter(node => node.right > bounds.right + 1).slice(0,15)};
      });
      expect(overflow.scrollWidth, JSON.stringify(overflow)).toBeLessThanOrEqual(overflow.width + 1);
      await info.attach('account-appearance',{body:await page.screenshot(),contentType:'image/png'});
      await page.reload();
      await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
      await expect(page.getByRole('region',{name:'Appearance',exact:true})).toBeVisible();
      await expect(page.getByRole('region',{name:'My profile',exact:true})).toHaveCount(0);
      await page.getByRole('button',{name:'Close profile'}).click();
      await expect(page).toHaveURL(/source=acceptance/);
      expect(new URL(page.url()).searchParams.has('account')).toBe(false);
    });
  }
}


test('Stellar account can exit to Classic and return without closing its gallery', async ({page}) => {
  await accountFixture(page,'stellar');
  await page.goto('/?account=appearance');
  await expect(page.getByRole('heading',{name:'Appearance',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'light',exact:true}).click();
  await expect(page.locator('html')).not.toHaveAttribute('data-appearance',/stellar/);
  await expect(page.getByTestId('stellar-navigation-rail')).toHaveCount(0);
  await expect(page.getByRole('dialog',{name:'SterlingHQ profile'})).toBeVisible();
  await page.getByRole('button',{name:'Apply Stellar Dark',exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-appearance','stellar-dark');
  await expect(page.getByRole('heading',{name:'Appearance',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Close profile'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('Stellar account mobile Back preserves an unsaved draft across repeated presses', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await accountFixture(page,'stellar');
  await page.goto('/?account=profile');
  await expect(page.getByLabel('Profile display name')).toHaveValue('Sterling Operator');
  await page.getByLabel('Profile display name').fill('Keep this draft');
  await page.goBack();
  await expect(page.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
  await page.goBack();
  await expect(page.getByLabel('Profile display name')).toHaveValue('Keep this draft');
  await page.goBack();
  await expect(page.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
  await page.getByRole('button',{name:'Discard and close'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});
