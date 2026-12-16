import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {expect,test} from '@playwright/test';

import {mockStellarApp} from './fixtures/stellarFixture';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

test.beforeEach(async({page,baseURL})=>{if(baseURL&&new URL(baseURL).hostname==='stellar.test')await serveStellarBuild(page);});

test.describe('Application navigation',()=>{
// Theme, viewport, palette and density contracts live in stellar-architecture.spec.ts.
test('classic retains its compact rail and top navigation',async({page})=>{
  await page.setViewportSize({width:1440,height:960});await mockGuidelinesApp(page,'light');await page.goto('/kite');
  await expect(page.getByRole('complementary',{name:'Kite navigation'})).toBeVisible();
  await expect(page.getByTestId('stellar-app-shell')).toHaveCount(0);await expect(page.locator('.kite-topnav')).toBeVisible();
});
test('phone account settings restore focus to the account opener',async({page})=>{
  await page.setViewportSize({width:390,height:844});await mockStellarApp(page);await page.goto('/kite');
  const trigger=page.getByRole('button',{name:'Open navigation',exact:true});await trigger.click();
  await page.getByRole('dialog',{name:'SterlingHQ navigation'}).getByRole('button',{name:'Close navigation'}).click();
  const accountOpener=page.getByRole('button',{name:'Menu',exact:true});await accountOpener.click();
  const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});await expect(profile).toBeVisible();
  await expect(page.getByRole('dialog',{name:'SterlingHQ navigation'})).toHaveCount(0);
  await profile.getByRole('button',{name:'Close profile',exact:true}).click();
  await expect(page.getByTestId('stellar-app-shell')).not.toHaveAttribute('inert','');await expect(accountOpener).toBeFocused();
});
test('theme and interface switching preserve the media document',async({page})=>{
  await page.setViewportSize({width:1440,height:960});await mockStellarApp(page);await page.goto('/radio');
  const frame=page.getByTestId('sterling-radio-frame');await expect(frame).toBeAttached();const document=await frame.elementHandle();
  await page.getByRole('button',{name:'Switch to Stellar Dark'}).click();expect(await document!.evaluate(node=>node.isConnected)).toBe(true);
  await expect(page.getByTestId('stellar-app-shell')).toBeVisible();
  await page.getByRole('button',{name:'Menu',exact:true}).click();await page.getByRole('dialog',{name:'Account and navigation'}).getByRole('button',{name:/^Appearance(?:\s|$)/}).click();
  const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});await profile.getByRole('button',{name:'Classic interface',exact:true}).click();
  await expect(page.getByTestId('stellar-app-shell')).toHaveCount(0);expect(await document!.evaluate(node=>node.isConnected)).toBe(true);
  await profile.getByRole('button',{name:'Close profile',exact:true}).click();await expect(page.locator('.workspace-header')).toBeVisible();
});
});
