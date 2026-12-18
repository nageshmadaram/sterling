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
  await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();
  await picker.getByLabel('Studio palette').selectOption('dark');await page.keyboard.press('Escape');
  await expect(page.getByTestId(`sterling-${kind}-workspace`)).toHaveAttribute('aria-busy','false');
  await expect(frame.locator('body')).toHaveAttribute('data-edition','studio');
  await expect(frame.locator('html')).toHaveAttribute('data-color-scheme','dark');
  const closeSearch=page.getByRole('button',{name:'Close search',exact:true});if(await closeSearch.isVisible())await closeSearch.click();
  await page.evaluate(feature=>dispatchEvent(new CustomEvent(`sterling-${feature}-command`,{detail:{action:'navigate',value:'home'}})),kind);
  await test.info().attach('media-layout-state',{body:JSON.stringify(await frame.locator('body').evaluate(el=>({width:innerWidth,classes:document.documentElement.className,tone:el.getAttribute('data-tone'),scene:document.getElementById('radio-watch-scene')&&getComputedStyle(document.getElementById('radio-watch-scene')!).display,styles:[...document.styleSheets].map(s=>s.href)}))),contentType:'application/json'});
  if(kind==='tv')await expect(frame.locator('.su-tv-feature')).toBeVisible();
  else await expect(frame.locator('#su-echo-feature')).toBeVisible();
 },{workspace:kind==='tv'?'Space':'Echo',width,height:width===768?1024:width===390?844:900,mediaRoot:frame.locator('body')});
});
