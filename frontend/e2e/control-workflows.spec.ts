import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockStellarApp} from './fixtures/stellarFixture';
const themes=['sterling-control','sterling-control-dark'] as const;
test.beforeEach(async({page})=>serveStellarBuild(page));
for(const theme of themes){
 test(`${theme}: nested appearance preview uses topmost Back and restores its opener`,async({page})=>{
  await page.setViewportSize({width:390,height:844});await mockStellarApp(page,theme);await page.goto('/hub?account=appearance');
  const profile=page.getByRole('dialog',{name:'Sterling profile',exact:true});await expect(profile).toBeVisible();
  const opener=profile.getByRole('button',{name:'Preview Meridian Dark',exact:true});await opener.click();
  const preview=page.getByRole('dialog',{name:'Meridian Dark preview',exact:true});await expect(preview).toBeVisible();
  expect(await preview.evaluate(el=>Number(getComputedStyle(el).zIndex))).toBeGreaterThan(await profile.evaluate(el=>Number(getComputedStyle(el).zIndex)));
  await expect(page.locator('.profile-panel')).toHaveAttribute('inert');await page.goBack();await expect(preview).toHaveCount(0);await expect(profile).toBeVisible();await expect(opener).toBeFocused();
  await page.keyboard.press('Escape');await expect(profile).toHaveCount(0);await expect(page.getByTestId('stellar-app-shell')).not.toHaveAttribute('inert');
 });
 test(`${theme}: narrow workspace reflows and position detail keeps selection and filters`,async({page})=>{
  await page.setViewportSize({width:1440,height:960});await mockStellarApp(page,theme);await page.goto('/kite');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:20000});
  await page.locator('.st-stage').evaluate(el=>{el.style.width='620px';el.style.maxWidth='100%';});
  await expect.poll(()=>page.locator('.st-workbench').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(1);
  await page.goto('/kite?page=positions');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:20000});const search=page.getByRole('textbox',{name:'Search positions'});await search.fill('ALPHA');await expect(search).toHaveValue('ALPHA');
  const selected=page.getByRole('checkbox',{name:'Select ALPHA MIS',exact:true});await selected.check();
  await page.getByRole('button',{name:'More actions for ALPHA',exact:true}).click();await page.getByRole('menuitem',{name:'Info',exact:true}).click();
  await expect(page.getByRole('dialog',{name:'ALPHA',exact:true})).toBeVisible();await page.getByRole('button',{name:'Close position details',exact:true}).click();await expect(selected).toBeChecked();await expect(search).toHaveValue('ALPHA');
  const table=page.getByRole('region',{name:'Positions table',exact:true});await table.focus();await expect(table).toBeFocused();
 });
 test(`${theme}: 200-percent-equivalent viewport retains all primary navigation and controls`,async({page})=>{
  // 720 CSS pixels represent a 1440px display at 200% browser zoom. This is
  // a reflow check, not a claim to emulate browser chrome or physical hardware.
  await page.setViewportSize({width:720,height:500});await page.emulateMedia({reducedMotion:'reduce'});await mockStellarApp(page,theme);await page.goto('/kite');
  const open=page.getByRole('button',{name:'Open navigation',exact:true});await open.click();await page.getByRole('navigation',{name:'Application navigation'}).getByRole('link',{name:'Orders',exact:true}).click();
  await expect(page.locator('.control-page-header h1')).toHaveText('Orders');await expect(open).toBeFocused();
  const geometry=await page.evaluate(()=>({width:document.documentElement.scrollWidth,viewport:innerWidth}));expect(geometry.width).toBeLessThanOrEqual(geometry.viewport+1);
  await page.getByRole('button',{name:'Open command palette',exact:true}).click();await expect(page.getByRole('combobox',{name:'Search Sterling'})).toBeFocused();await page.keyboard.press('Escape');
 });
 test(`${theme}: opted-out research cannot be reached through a direct page parameter`,async({page})=>{
  await mockStellarApp(page,theme);await page.goto('/kite?page=options-intelligence');await expect(page.locator('.control-page-header h1')).toHaveText('Overview');
  await expect(page.getByRole('link',{name:'Options Intelligence',exact:true})).toHaveCount(0);await expect(page).toHaveURL(/page=dashboard/);
 });
}
