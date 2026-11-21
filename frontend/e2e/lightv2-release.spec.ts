import {expect,test} from '@playwright/test';
import {mockStellarApp} from './fixtures/stellarFixture';
import {serveStellarBuild} from './fixtures/serveStellarBuild';

test.beforeEach(async({page})=>{await serveStellarBuild(page);});
for(const width of [320,390,844,1440]) {
  test(`LightV2 release ${width}: drawer, focus, profile and viewport`,async({page},info)=>{
    await page.setViewportSize({width,height:width===844?390:960});
    await mockStellarApp(page,'lightv2');
    await page.goto('/kite');
    await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:20_000});
    await expect(page.locator('html')).toHaveAttribute('data-appearance','lightv2');
    const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
    await expect(trigger).toBeVisible();await trigger.click();
    const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
    const close=drawer.getByRole('button',{name:'Close navigation',exact:true});
    await expect(close).toBeFocused();
    await page.keyboard.press('Shift+Tab');
    await expect(drawer.getByRole('button').last()).toBeFocused();
    await page.keyboard.press('Tab');await expect(close).toBeFocused();
    await page.keyboard.press('Escape');await expect(drawer).toHaveCount(0);await expect(trigger).toBeFocused();
    await trigger.click();await drawer.getByRole('button',{name:'Positions',exact:true}).click();
    await expect(drawer).toHaveCount(0);
    await expect(page.getByRole('region',{name:'Positions pane',exact:true})).toBeVisible();
    await page.goto('/kite?account=profile');
    const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});
    await expect(profile).toBeVisible();
    const name=page.getByLabel('Profile display name');await name.fill('A long profile name for responsive acceptance');
    if(width<=700) expect(await name.evaluate(node=>parseFloat(getComputedStyle(node).fontSize))).toBeGreaterThanOrEqual(16);
    const box=await profile.boundingBox();expect(box!.x).toBeGreaterThanOrEqual(0);expect(box!.x+box!.width).toBeLessThanOrEqual(width+1);
    await page.getByRole('button',{name:'Close profile',exact:true}).click();
    await expect(page.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
    await page.keyboard.press('Escape');await expect(name).toHaveValue('A long profile name for responsive acceptance');
    await page.screenshot({path:info.outputPath(`lightv2-${width}.png`)});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width+1);
  });
}
test('LightV2 release: no Kite grant hides trading and sends no broker requests',async({page})=>{
  await mockStellarApp(page,'lightv2');
  await page.route('**/api/v1/auth/me',route=>route.fulfill({json:{user_id:'limited',username:'Limited',role:'user',administrator:false,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:true},policy_revision:1}}));
  const requests:string[]=[];page.on('request',request=>{if(new URL(request.url()).pathname.startsWith('/api/v1/kite/'))requests.push(request.url());});
  await page.goto('/kite');
  await expect(page.getByRole('heading',{name:'Workspace unavailable'})).toBeVisible();
  await page.getByRole('button',{name:'Open navigation',exact:true}).click();
  const drawer=page.getByRole('dialog',{name:'SterlingHQ navigation'});
  await expect(drawer.getByRole('button',{name:'Kite',exact:true})).toHaveCount(0);
  await expect(drawer.getByRole('navigation',{name:/^(Arc|KITE) modules$/})).toHaveCount(0);
  // Workspace discovery starts collapsed; expand it before asserting grants.
  await drawer.getByRole('button',{name:'Workspaces',exact:true}).click();
  await expect(drawer.getByRole('button',{name:'Echo',exact:true})).toBeVisible();
  await expect(drawer.getByRole('button',{name:'Space',exact:true})).toBeVisible();
  expect(requests).toEqual([]);
});
