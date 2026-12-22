import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {test,expect} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockStellarApp} from './fixtures/stellarFixture';
// @ts-ignore supplied JavaScript comparison helper
import {compareStudio} from './studio-reference/compare.mjs';
for(const kind of ['tv','radio'] as const)for(const width of [390,768,1440])test(`${kind} actual protected document comparison ${width}`,async({page})=>{
 await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');
 await page.route('https://**',r=>r.abort());
 await page.route('**/api/v1/media/*/document**',async r=>{
  const feature=new URL(r.request().url()).pathname.split('/')[4];
  return r.fulfill({contentType:'text/html',body:await readFile(path.resolve(import.meta.dirname,`../../backend/app/media_templates/${feature}.html`),'utf8')});
 });
 const frame=page.frameLocator(`[data-testid="sterling-${kind}-frame"]`);
 await compareStudio(page,async()=>{
  await page.goto(`/${kind}?account=appearance`);
  const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();
  await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await expect(page.locator('.stellar-app')).toHaveAttribute('data-edition','studio');
  await picker.getByLabel('Studio palette').selectOption('dark');await page.keyboard.press('Escape');
  await expect(page.getByTestId(`sterling-${kind}-workspace`)).toHaveAttribute('aria-busy','false');
  await expect(frame.locator('body')).toHaveAttribute('data-edition','studio');
  await expect(frame.locator('html')).toHaveAttribute('data-color-scheme','dark');
  const closeSearch=page.getByRole('button',{name:'Close search',exact:true});if(await closeSearch.isVisible())await closeSearch.click();
  await page.evaluate(feature=>dispatchEvent(new CustomEvent(`sterling-${feature}-command`,{detail:{action:'navigate',value:'home'}})),kind);
  await test.info().attach('media-layout-state',{body:JSON.stringify(await frame.locator('body').evaluate(el=>({width:innerWidth,classes:document.documentElement.className,tone:el.getAttribute('data-tone'),scene:document.getElementById('radio-watch-scene')&&getComputedStyle(document.getElementById('radio-watch-scene')!).display,styles:[...document.styleSheets].map(s=>s.href)}))),contentType:'application/json'});
  await expect(page.getByRole('region',{name:'UI version updated'})).not.toBeVisible({timeout:10000});
  const header=await page.locator('.stellar-app>header').boundingBox();for(const label of [kind==='tv'?'Explore TV map':'Explore radio map',kind==='tv'?'Search TV channels':'Search radio stations']){const button=page.getByRole('button',{name:label,exact:true});await expect(button).toBeVisible();const box=await button.boundingBox();expect(box!.y+box!.height).toBeLessThanOrEqual(header!.y+header!.height+1);expect(box!.x).toBeGreaterThanOrEqual(header!.x);expect(box!.x+box!.width).toBeLessThanOrEqual(header!.x+header!.width+1);}
  await page.locator('.workspace-media-layer[data-active="true"] main h1').click(); // Compare the idle home, after exercising the real modal close/focus path.
  await test.info().attach('active-workspace-geometry',{body:JSON.stringify(await page.locator('.workspace-media-layer[data-active="true"] main').evaluate(el=>({workspace:el.getAttribute('aria-label'),display:getComputedStyle(el).display,padding:getComputedStyle(el).padding,width:el.getBoundingClientRect().width,title:el.querySelector('h1')?.textContent}))),contentType:'application/json'});
  if(kind==='tv')await expect(frame.locator('.su-tv-feature')).toBeVisible();
  else {await expect(frame.locator('#su-echo-feature')).toBeVisible();await expect(frame.locator('html')).toHaveAttribute('data-radio-home','1');const filters=frame.locator('.radio-header-chips:visible').first();if(await filters.count()){const feature=await frame.locator('#su-echo-feature').boundingBox(),filterBox=await filters.boundingBox();expect(feature!.y).toBeLessThan(filterBox!.y);}}
 },{workspace:kind==='tv'?'Space':'Echo',width,height:width===768?1024:width===390?844:900,mediaRoot:frame.locator('body')});
});
