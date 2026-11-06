import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

async function openNavigation(page: Page) {
  const trigger = page.getByRole('button',{name:'Open navigation',exact:true});
  if (await trigger.isVisible()) await trigger.click();
  const rail = page.getByTestId('stellar-navigation-rail');
  await expect(rail).toBeVisible();
  return rail;
}

for (const preset of ['stellar','stellar-dark'] as const) for (const width of [390,960,1440]) {
  test(`${preset} ${width}: one sidebar owns workspace and Kite workflows`,async({page},info)=>{
    await page.setViewportSize({width,height:960});
    await mockGuidelinesApp(page,preset,false,false,true);
    await page.goto('/kite');
    await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
    await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
    await expect(page.locator('.sterling-workspace-shell > aside')).toHaveCount(0);
    await expect(page.locator('.kite-topnav')).toHaveCount(0);
    const rail = await openNavigation(page);
    await expect(rail.getByRole('button',{name:'Dashboard',exact:true})).toHaveAttribute('aria-current','page');
    await page.screenshot({path:info.outputPath('unified-sidebar.png')});
    await rail.getByRole('button',{name:'Positions',exact:true}).click();
    if(width<=960) await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused();
    await openNavigation(page);
    await expect(rail.getByRole('button',{name:'Positions',exact:true})).toHaveAttribute('aria-current','page');
    await rail.locator('summary').filter({hasText:'Research'}).click();
    await rail.getByRole('button',{name:'PCR',exact:true}).click();
    await openNavigation(page);
    await expect(rail.getByRole('button',{name:'PCR',exact:true})).toHaveAttribute('aria-current','page');
    await rail.getByRole('button',{name:'Search and commands'}).click();
    const commands=page.getByRole('dialog',{name:'Global Command Palette'});
    await expect(commands).toBeVisible();
    await expect(commands.getByRole('textbox')).toBeFocused();
    await page.keyboard.press('Escape');
    if(width<=960) await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused();
    await openNavigation(page);
    await rail.getByRole('button',{name:'Customize workspace'}).click();
    const layout=page.getByRole('dialog',{name:/Customize/});
    await expect(layout).toBeVisible();
    await expect(layout.getByText('Kite navigation',{exact:true})).toHaveCount(0);
    await page.keyboard.press('Escape');
    await openNavigation(page);
    await rail.locator('summary').filter({hasText:'Workspace'}).click();
    await expect(rail.getByRole('button',{name:'Settings',exact:true})).toBeVisible();
    await expect(rail.getByRole('button',{name:'Help',exact:true})).toBeVisible();
    await expect(rail.getByRole('button',{name:'To-do',exact:true})).toBeVisible();
    const audit=await new AxeBuilder({page}).include('.stellar-rail').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
    expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
    const bounds=await rail.boundingBox();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(width);
    await page.screenshot({path:info.outputPath('sidebar-workflows.png')});
    await rail.getByRole('button',{name:'Echo',exact:true}).click();
    await expect(page).toHaveURL(/\/radio$/);
    await openNavigation(page);
    await expect(rail.getByRole('navigation',{name:'Kite tools'})).toHaveCount(0);
    await expect(rail.getByRole('button',{name:'Echo',exact:true})).toHaveAttribute('aria-current','page');
    await rail.getByRole('button',{name:'Kite',exact:true}).click();
    await expect(page).toHaveURL(/\/kite$/);
    await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
    await expect(page.locator('.sterling-workspace-shell > aside')).toHaveCount(0);
  });
}

test('classic retains one compact rail and hides no primary destinations',async({page})=>{
  await page.setViewportSize({width:1440,height:960});
  await mockGuidelinesApp(page,'light');
  await page.goto('/kite');
  await expect(page.getByRole('complementary',{name:'Kite navigation'})).toBeVisible();
  await expect(page.getByTestId('stellar-navigation-rail')).toHaveCount(0);
  await expect(page.locator('.kite-topnav')).toBeVisible();
});

test('sidebar keeps saved visibility and ordering without exposing admin destinations',async({page})=>{
  await page.setViewportSize({width:1440,height:960});
  await mockGuidelinesApp(page,'stellar',false,false,true,{
    'sterling.experience.options.v1':JSON.stringify({navHidden:['astro','holdings'],navOrder:['positions','orders']}),
  });
  await page.route('**/api/v1/auth/me',route=>route.fulfill({json:{
    user_id:'guidelines',username:'Guidelines',role:'user',administrator:false,
    features:{kite:true,radio:false,tv:false},visibility:{kite:true,radio:false,tv:false},policy_revision:1,
  }}));
  await page.goto('/kite');
  await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
  const rail=await openNavigation(page);
  await expect(rail.getByRole('button',{name:'Echo',exact:true})).toHaveCount(0);
  await expect(rail.getByRole('button',{name:'Space',exact:true})).toHaveCount(0);
  await expect(rail.getByRole('button',{name:'Manage',exact:true})).toHaveCount(0);
  await expect(rail.locator('button').filter({hasText:'Holdings'})).toHaveCount(0);
  await expect(rail.locator('button').filter({hasText:'Astrology'})).toHaveCount(0);
  const shortcuts=rail.getByRole('navigation',{name:'Kite tools'});
  await expect(shortcuts.getByRole('button').first()).toHaveText('Positions');
  await expect(shortcuts.getByRole('button').nth(1)).toHaveText('Orders');
});

test('mobile sidebar traps focus, closes with Escape, and survives a desktop resize',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await mockGuidelinesApp(page,'stellar-dark');
  await page.goto('/kite');
  await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
  const rail=await openNavigation(page);
  await expect(rail.getByRole('button',{name:'Close navigation',exact:true})).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(rail.getByRole('button',{name:'Account & appearance',exact:true})).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(rail.getByRole('button',{name:'Close navigation',exact:true})).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(rail).toHaveAttribute('inert','');
  await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused();
  await openNavigation(page);
  await page.setViewportSize({width:1440,height:960});
  await expect(rail).not.toHaveAttribute('role','dialog');
  await expect(rail).not.toHaveAttribute('inert','');
  await expect(page.locator('.sterling-workspace-shell > aside')).toHaveCount(0);
  expect(await page.evaluate(()=>document.body.style.overflow)).not.toBe('hidden');
  await page.setViewportSize({width:390,height:844});
  await expect(rail).toHaveAttribute('inert','');
});

test('appearance switching removes and restores the shared sidebar without resetting Kite',async({page})=>{
  await page.setViewportSize({width:1440,height:960});
  await mockGuidelinesApp(page,'stellar');
  await page.goto('/kite');
  await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
  const rail=await openNavigation(page);
  await rail.getByRole('button',{name:'Positions',exact:true}).click();
  const workspace=await page.locator('.sterling-workspace-shell').elementHandle();
  await rail.getByRole('button',{name:'Account & appearance',exact:true}).click();
  const profile=page.getByRole('dialog',{name:'Sterling profile'});
  await expect(profile).toBeVisible();
  await profile.getByRole('tab',{name:'Appearance',exact:true}).click();
  await profile.getByRole('button',{name:'light',exact:true}).click();
  await expect(page.getByTestId('stellar-navigation-rail')).toHaveCount(0);
  await expect(page.getByRole('complementary',{name:'Kite navigation'})).toHaveCount(1);
  expect(await workspace!.evaluate(node=>node.isConnected)).toBe(true);
  await profile.getByRole('button',{name:'Apply Stellar Dark',exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-appearance','stellar-dark');
  await expect(page.locator('.sterling-workspace-shell > aside')).toHaveCount(0);
  await profile.getByRole('button',{name:'Close profile',exact:true}).click();
  const restored=await openNavigation(page);
  await expect(restored.getByRole('button',{name:'Positions',exact:true})).toHaveAttribute('aria-current','page');
  expect(await workspace!.evaluate(node=>node.isConnected)).toBe(true);
});

test('mobile account dialog returns focus without duplicate workspace switching',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await mockGuidelinesApp(page,'stellar');
  await page.goto('/kite');
  await expect(page.locator('.stellar-kite-navigation')).toBeAttached();
  const rail=await openNavigation(page);
  await rail.getByRole('button',{name:'Account & appearance',exact:true}).click();
  const profile=page.getByRole('dialog',{name:'Sterling profile'});
  await expect(profile).toBeVisible();
  await expect(page.getByRole('dialog',{name:'Sterling navigation'})).toHaveCount(0);
  await profile.getByRole('button',{name:'Close profile',exact:true}).click();
  await expect(page.locator('.workspace-shell')).not.toHaveAttribute('inert','');
  await expect(page.locator('.term-root')).not.toHaveAttribute('inert','');
  await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused();
  await openNavigation(page);
  await expect(rail.getByRole('button',{name:'Switch workspace',exact:true})).toHaveCount(0);

});
