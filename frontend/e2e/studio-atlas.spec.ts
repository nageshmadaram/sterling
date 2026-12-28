import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {test,expect} from '@playwright/test';
import {mockStellarApp} from './fixtures/stellarFixture';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {compareDesignView} from './studio-reference/compare.mjs';

for(const width of [390,1440])test(`ARC atlas native viewport review ${width}`,async({page})=>{
 test.setTimeout(120000);
 const atlas=process.env.ARC_DESIGN_ATLAS;test.skip(!atlas,'Set ARC_DESIGN_ATLAS to the reviewed design directory.');
 const height=width===390?844:900;await page.setViewportSize({width,height});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));let writes=0;page.on('request',r=>{if(r.method()!=='GET'&&/\/kite\/(orders|gtt)/.test(r.url()))writes++;});
 await page.goto('/kite?account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');await expect(page.getByRole('region',{name:'UI version updated'})).not.toBeVisible({timeout:10000});
 const reports=[];
 for(const [id,design] of [['dashboard','overview'],['positions','positions'],['orders','orders'],['holdings','holdings'],['pcr','pcr'],['backtest','backtest']] as const){
  await page.evaluate(id=>{dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'overview'}));dispatchEvent(new CustomEvent('kite-nav-click',{detail:id}));},id);
  await expect(page.locator('.st-kite h1').first()).toBeVisible();await page.waitForTimeout(250);await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);
  const report=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(atlas!,'prototype.html')).href+`?screen=${design}`,width,height,dest:`test-results/studio-atlas/${design}-${width}`});reports.push({id,...report});
  expect(report.actual.documentOverflow).toBeLessThanOrEqual(1);expect(report.actual.fontWeight).toBe(report.design.fontWeight);expect(report.actual.fontSize).toBe(report.design.fontSize);expect(report.actual.x).toBe(report.design.x);
 }
 await page.evaluate(()=>dispatchEvent(new CustomEvent('kite-nav-click',{detail:'dashboard'})));
 await expect(page.locator('.st-kite h1').first()).toHaveText('Overview');
 const navigation=width===390?page.getByRole('navigation',{name:'Mobile navigation'}):page.getByRole('complementary',{name:'Workspace navigation'});await navigation.getByRole('button',{name:'Signals',exact:true}).click();await expect(page.locator('.st-kite')).toHaveAttribute('data-view','signals');
 const tabs=page.getByRole('tablist',{name:'Signal engine'});await expect(tabs).toBeVisible();
 const labels=await tabs.getByRole('tab').evaluateAll(items=>items.map(i=>i.getAttribute('aria-label')!));
 for(let i=0;i<labels.length;i++){
  const tab=tabs.getByRole('tab',{name:labels[i],exact:true});await tab.click();await expect(tab).toHaveAttribute('aria-selected','true');await page.waitForTimeout(180);
  await expect(page.locator('.st-kite')).toHaveAttribute('data-view','signals');
  const geometry=await tab.evaluate(el=>{const r=el.getBoundingClientRect(),p=el.parentElement!.getBoundingClientRect();return {visible:r.left>=p.left-1&&r.right<=p.right+1,overflow:document.documentElement.scrollWidth-innerWidth}});
  expect(geometry.visible,labels[i]).toBe(true);expect(geometry.overflow,labels[i]).toBeLessThanOrEqual(1);
  await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);
  await page.screenshot({path:`test-results/studio-atlas/strategy-${i}-${width}.png`,animations:'disabled'});
 }
 expect(writes).toBe(0);expect(errors).toEqual([]);await mkdir('test-results/studio-atlas',{recursive:true});await writeFile(`test-results/studio-atlas/review-${width}.json`,JSON.stringify({reports,strategies:labels,errors,orderWrites:writes},null,2));
});
