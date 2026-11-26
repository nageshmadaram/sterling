import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

for(const [width,theme] of [[901,'light'],[1280,'light'],[1600,'light'],[1440,'dark']] as const){
 test(`Desktop Classic drawer ${width}px ${theme}`,async({page},info)=>{
  await page.setViewportSize({width,height:960});
  await serveStellarBuild(page);
  await mockGuidelinesApp(page,theme,false,false,true);
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/kite?page=pcr');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  const trigger=page.locator('.sterling-header-row').getByRole('button',{name:'Open navigation'});
  await trigger.click();
  const drawer=page.getByRole('dialog',{name:'Arc navigation'});
  const main=drawer.locator('.sterling-classic-nav-main');
  const footer=drawer.locator('.sterling-classic-nav-footer');
  const trading=drawer.locator('[data-group="trading"]');
  const pinned=drawer.locator('[data-group="pinned"]');
  const active=pinned.locator('.sterling-classic-nav-item[data-current="true"]');
  await expect(drawer).toHaveCSS('display','flex');
  await expect(drawer).toHaveCSS('flex-direction','column');
  await expect(drawer).toHaveCSS('overflow-y','hidden');
  await expect(drawer.locator('.sterling-classic-nav-mark')).toHaveCSS('display','grid');
  await expect(main).toHaveCSS('overflow-y','auto');
  await expect(footer).toHaveCSS('display','flex');
  await expect(footer.locator('.sterling-classic-nav-footer-primary')).toHaveCSS('display','grid');
  await expect(active).toHaveCount(1);
  await expect(active.locator('.sterling-classic-nav-link')).toHaveCSS('display','flex');
  await expect(active.locator('.sterling-classic-nav-link')).toHaveCSS('border-top-width','0px');
  await expect(active.locator('.sterling-classic-nav-indicator')).toBeVisible();
  await expect(trading.locator('.sterling-classic-nav-collapse')).toHaveCSS('display','none');
  expect(await drawer.evaluate(el=>getComputedStyle(el).getPropertyValue('--drawer-bg').trim())).toBe(theme==='dark'?'#0f172a':'#fff');
  const footerAtBottom=async()=>{
   const d=await drawer.boundingBox(),f=await footer.boundingBox();
   return d&&f?Math.abs(d.y+d.height-f.y-f.height):Infinity;
  };
  await expect.poll(footerAtBottom).toBeLessThanOrEqual(2);
  await trading.getByRole('button',{name:'Trading',exact:true}).click();
  await expect(trading.locator('.sterling-classic-nav-link').first()).toBeVisible();
  await trading.getByRole('button',{name:'Trading',exact:true}).click();
  await expect(trading.locator('.sterling-classic-nav-collapse')).toHaveCSS('display','none');
  await drawer.getByRole('button',{name:'Edit pinned pages'}).click();
  await expect(drawer.locator('.sterling-classic-nav-pin-choice').first()).toHaveCSS('display','flex');
  await drawer.getByRole('button',{name:'Done editing pinned pages'}).click();
  await drawer.getByRole('button',{name:'Search navigation',exact:true}).click();
  const search=drawer.getByRole('searchbox',{name:'Search navigation pages'});
  await search.fill('PCR');
  await expect(drawer.locator('.sterling-classic-nav-results .sterling-classic-nav-link').first()).toHaveCSS('display','flex');
  await expect(drawer.locator('.sterling-classic-nav-footer-utilities')).toBeVisible();
  await search.fill('');
  await drawer.getByRole('button',{name:'Close search'}).click();
  await page.setViewportSize({width,height:720});
  await expect.poll(async()=>Math.abs((await drawer.boundingBox())!.height-
    await page.evaluate(()=>Math.floor(window.visualViewport?.height??innerHeight)))).toBeLessThanOrEqual(2);
  await expect.poll(footerAtBottom).toBeLessThanOrEqual(2);
  await info.attach('desktop-drawer',{body:await page.screenshot(),contentType:'image/png'});
  await drawer.getByRole('button',{name:'Close navigation'}).click();
  await expect(drawer).toHaveCount(0);
 });
}
