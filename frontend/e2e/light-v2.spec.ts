import {expect,test} from '@playwright/test';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

// LightV2 must keep Classic Light's pages and avoid the Stellar workbench shell.
// Everything runs against an isolated, non-trading fixture.
test.describe('LightV2 navigation and account',()=>{
  test('desktop uses the classic workspace with an opt-in grouped navigation drawer',async({page})=>{
    await page.setViewportSize({width:1440,height:960});
    await mockGuidelinesApp(page,'light-v2');
    await page.goto('/kite');
    await expect(page.locator('html')).toHaveAttribute('data-appearance','light-v2');
    await expect(page.getByTestId('stellar-app-shell')).toHaveCount(0);
    await expect(page.locator('.kite-topnav')).toBeVisible();
    await expect(page.getByRole('complementary',{name:'Kite navigation'})).toHaveCount(0);
    const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
    await trigger.click();
    const drawer=page.getByRole('dialog',{name:'Sterling navigation'});
    await expect(drawer).toBeVisible();
    await expect(drawer.getByRole('button',{name:'KITE'}).or(drawer.getByRole('button',{name:'KITE workspace'}))).toHaveCount(1);
    await drawer.getByRole('button',{name:'System',exact:true}).click();
    await expect(drawer.getByRole('button',{name:'Pull requests',exact:true})).toBeVisible();
    await drawer.getByRole('button',{name:'Tools',exact:true}).click();
    await expect(drawer.getByRole('button',{name:'Search & commands'})).toBeVisible();
    await drawer.getByRole('searchbox',{name:'Filter navigation'}).fill('PCR');
    await expect(drawer.getByRole('button',{name:'PCR analytics'})).toBeVisible();
    await expect(drawer.getByRole('button',{name:'Positions'})).toHaveCount(0);
    await drawer.getByRole('button',{name:'PCR analytics'}).click();
    await expect(drawer).toHaveCount(0);
    await trigger.click();
    await expect(page.getByRole('dialog',{name:'Sterling navigation'}).getByRole('button',{name:'PCR analytics'})).toHaveAttribute('aria-current','page');
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog',{name:'Sterling navigation'})).toHaveCount(0);
  });
  test('phone drawer stays inside viewport and account settings use separate sections',async({page})=>{
    await page.setViewportSize({width:390,height:844});
    await mockGuidelinesApp(page,'light-v2');
    await page.goto('/kite');
    const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
    await trigger.click();
    const drawer=page.getByRole('dialog',{name:'Sterling navigation'});
    await expect(drawer).toBeVisible();
    const bounds=await drawer.boundingBox();
    expect(bounds).not.toBeNull();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(390);
    await drawer.getByRole('button',{name:/Profile & appearance/}).click();
    await expect(drawer).toHaveCount(0);
    const profile=page.getByRole('dialog',{name:'Sterling profile'});
    await expect(profile).toBeVisible();
    await expect(profile.getByRole('tab',{name:/Appearance/})).toBeVisible();
    await profile.getByRole('tab',{name:/Appearance/}).click();
    await expect(profile.getByRole('button',{name:'Apply LightV2'})).toBeVisible();
    await profile.getByRole('button',{name:'Close profile'}).click();
    await expect(trigger).toBeFocused();
  });
  test('plain Light remains unchanged and has no LightV2 navigation trigger',async({page})=>{
    await page.setViewportSize({width:390,height:844});
    await mockGuidelinesApp(page,'light');
    await page.goto('/kite');
    await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toHaveCount(0);
    await expect(page.getByTestId('stellar-app-shell')).toHaveCount(0);
  });
});
