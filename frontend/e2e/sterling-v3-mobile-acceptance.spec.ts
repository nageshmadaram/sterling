import {devices,expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

/** Browser-level acceptance contract for V3; no real broker or media services.
 * Run against an exact frontend dist, with independent WebKit/Chromium contexts. */
test('V3 media-only phone keeps trading hidden, one active player and a usable workspace selector',async({browser,browserName})=>{
 test.skip(browserName==='firefox','Mobile device emulation requires Chromium or WebKit');
 const device=browserName==='webkit'?devices['iPhone 13']:devices['Pixel 5'];
 const context=await browser.newContext({...device,baseURL:'http://stellar.test'});
 const page=await context.newPage();
 try{
  await serveStellarBuild(page);
  await mockGuidelinesApp(page,'stellar',false,false,true,{},{kite:false,radio:true,tv:true});
  await page.goto('http://stellar.test/hub');
  await expect(page.getByRole('heading',{name:/Welcome/})).toBeVisible();
  await expect(page.getByRole('button',{name:/Current workspace:.*Choose workspace/})).toBeVisible();
  await expect(page.getByRole('button',{name:'KITE workspace'})).toHaveCount(0);
  await expect(page.locator('.st-hub .st-workspace-art-kite')).toHaveCount(0);
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);

  await page.goto('http://stellar.test/tv');
  await expect(page.locator('[data-testid="sterling-tv-frame"]')).toHaveCount(1);
  await expect(page.locator('[data-testid="sterling-radio-frame"]')).toHaveCount(0);
  await page.getByRole('button',{name:/Current workspace:.*Choose workspace/}).click();
  const chooser=page.getByRole('dialog',{name:'Choose your workspace'});
  await expect(chooser).toBeVisible();
  await expect(chooser.getByText(/Markets, portfolios and trading/)).toHaveCount(0);
  await chooser.getByRole('link',{name:/Open Echo/}).click();
  await expect(page.locator('[data-testid="sterling-radio-frame"]')).toHaveCount(1);
  await expect(page.locator('[data-testid="sterling-tv-frame"]')).toHaveCount(0);
  await page.getByRole('button',{name:'Open navigation'}).click();
  const drawer=page.getByRole('dialog',{name:'Sterling navigation'});
  await expect(drawer).toBeVisible();
  await expect(page.locator('[data-testid="sterling-radio-frame"]')).toHaveCount(1);
  await drawer.getByRole('button',{name:'Close navigation'}).click();
  await expect(drawer).toHaveCount(0);
  const bounds=await page.locator('.workspace-media-deck[data-active="true"]').boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.width).toBeGreaterThan(0);
  expect(bounds!.height).toBeGreaterThan(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)).toBeLessThanOrEqual(1);
 }finally{await context.close();}
});

test('V3 direct unassigned KITE link remains denied and never advertises broker features',async({page})=>{
 await serveStellarBuild(page);
 await mockGuidelinesApp(page,'stellar',false,false,true,{},{kite:false,radio:true,tv:true});
 await page.goto('http://stellar.test/kite');
 await expect(page.getByRole('heading',{name:'Workspace unavailable'})).toBeVisible();
 await expect(page.locator('.st-module-nav')).toHaveCount(0);
 await expect(page.getByRole('button',{name:/Current workspace: KITE/})).toHaveCount(0);
 await expect(page.locator('iframe')).toHaveCount(0);
 expect(await page.title()).not.toMatch(/KITE/i);
});
