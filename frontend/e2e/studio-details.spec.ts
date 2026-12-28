import {mkdir,writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {test,expect,type Page} from '@playwright/test';
import {openStudio,nav,optionChainReview} from './fixtures/arcNativeReview';
import {compareDesignView} from './studio-reference/compare.mjs';
const root='test-results/arc-details';
async function instrument(page:Page){await nav(page,'positions');await page.getByRole('button',{name:'More actions for ALPHA',exact:true}).click();await page.getByRole('menuitem',{name:'Chart',exact:true}).click();await expect(page.locator('.su-instrument-pane')).toBeVisible();}
const preferences=[['appearance','Appearance','appearance'],['typography','Typography','typography'],['navigation','Navigation','navigation'],['start-screen','Start screen','start-screen'],['strategy-order','Strategy order','navigation'],['density','Density & scale','density'],['motion','Motion','motion'],['ticker','Market ticker','navigation'],['icons','Icons','icons']] as const;
for(const width of [390,1440])for(const tone of ['light','dark'])test(`ARC instrument and presentation views ${tone} ${width}`,async({page})=>{
 test.setTimeout(240000);const height=width===390?844:900;await page.setViewportSize({width,height});await openStudio(page,tone);await page.route('**/api/v1/kite/option-chain?*',route=>route.fulfill({json:optionChainReview()}));const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 await mkdir(root,{recursive:true});const reports:unknown[]=[];const reference=process.env.ARC_DESIGN_ATLAS?await page.context().newPage():undefined;
 async function capture(id:string,designId:string){
  await page.waitForTimeout(180);await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);const overflow=await page.locator('.stellar-app').evaluate(el=>el.scrollWidth-el.clientWidth);expect.soft(overflow,id).toBeLessThanOrEqual(1);
  let comparison;if(reference)comparison=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${designId}&theme=${tone}`,width,height,dest:`${root}/pairs/${id}-${tone}-${width}`,referencePage:reference});
  if(comparison)for(const key of ['fontSize','fontWeight','x'] as const)expect.soft(comparison.actual[key],`${id} ${key}`).toBe(comparison.design[key]);
  reports.push({id,designId,width,tone,comparison,overflow});await writeFile(`${root}/report-${tone}-${width}.json`,JSON.stringify({reports,errors},null,2));await page.screenshot({path:`${root}/${id}-${tone}-${width}.png`,animations:'disabled'});
 }
 await instrument(page);const pane=page.locator('.su-instrument-pane');const tabs=pane.getByRole('tablist',{name:'Instrument views'});
 for(const [label,id] of [['Chart','instrument'],['Option chain','option-chain'],['Fundamentals','fundamentals'],['OI Change','oi-change'],['Open Interest','open-interest']]){
  await tabs.getByRole('tab',{name:new RegExp('^'+label)}).click();await expect(page.locator('.st-kite h1')).toHaveText('ALPHA · '+label);await capture('instrument-'+id,id);
  if(id==='option-chain'){
   const contrast=await pane.locator('.su-option-chain').evaluate(el=>{const name=el.querySelector('span')!;return {name:getComputedStyle(name).color,ink:getComputedStyle(el).getPropertyValue('--su-ink').trim()};});expect(contrast.name).toBe(tone==='dark'?'rgb(237, 241, 235)':'rgb(32, 38, 32)');
   const table=pane.getByRole('region',{name:'Option chain table',exact:true});await pane.getByRole('button',{name:'Greeks',exact:true}).click();await expect(table).toHaveAttribute('data-view-mode','greeks');await table.evaluate(el=>el.scrollLeft=el.scrollWidth);const alignment=await table.evaluate(el=>{const header=el.querySelector('.su-chain-table-header')!.getBoundingClientRect(),row=el.querySelector('.su-chain-row')!.getBoundingClientRect();return {x:Math.abs(header.x-row.x),width:Math.abs(header.width-row.width)};});expect(alignment.x).toBeLessThanOrEqual(1);expect(alignment.width).toBeLessThanOrEqual(1);await capture('instrument-greeks','option-chain');await pane.getByRole('button',{name:'OI',exact:true}).click();
  }
  if(id==='open-interest')await expect(pane.getByText('0.60',{exact:true})).toBeVisible();
 }
 await pane.getByRole('button',{name:'Close instrument view',exact:true}).click();await nav(page,'connect');await expect(page.locator('.kite-settings-hub')).toBeVisible();await page.evaluate(()=>dispatchEvent(new CustomEvent('kite-connect-section',{detail:'experience'})));
 for(const [id,label,design] of preferences){
  if(width===390)await page.getByLabel('Settings section',{exact:true}).selectOption('experience:'+id);else await page.getByRole('group',{name:'Presentation settings',exact:true}).getByRole('button',{name:label,exact:true}).click();
  await expect(page.locator('.settings-editor')).toHaveAttribute('data-experience-view',id);
  if(width===1440){const layout=await page.locator('.kite-settings-layout').evaluate(el=>{const nav=el.querySelector('nav')!.getBoundingClientRect(),editor=el.querySelector('.st-settings-editor')!.getBoundingClientRect();return {display:getComputedStyle(el).display,y:Math.abs(nav.top-editor.top),right:editor.right,x:editor.left-nav.right};});expect(layout.display).toBe('grid');expect(layout.y).toBeLessThanOrEqual(1);expect(layout.x).toBeGreaterThanOrEqual(20);expect(layout.right).toBeLessThanOrEqual(width);}
await expect(page.locator('.st-kite h1')).toHaveText(label);await capture('preference-'+id,design);
  if(id==='appearance'){
   const picker=page.getByRole('region',{name:'UI version settings',exact:true});const button=picker.getByRole('button',{name:'Apply version',exact:true});const colors=await button.evaluate(el=>({color:getComputedStyle(el).color,background:getComputedStyle(el).backgroundColor}));expect(colors.color).toBe('rgb(23, 32, 28)');expect(colors.background).toBe('rgb(215, 248, 119)');
   if(width===1440){const selected=page.getByRole('group',{name:'Presentation settings'}).getByRole('button',{name:'Appearance',exact:true});expect(await selected.evaluate(el=>getComputedStyle(el).color)).toBe(tone==='dark'?'rgb(237, 241, 235)':'rgb(32, 38, 32)');}
  }
  if(id==='ticker'){
   const label=page.getByText('Print time (IST)',{exact:true});const layout=await label.evaluate(el=>{const input=el.querySelector('input')!;return {direction:getComputedStyle(el).flexDirection,inputWidth:input.getBoundingClientRect().width,height:el.getBoundingClientRect().height};});expect(layout.direction).toBe('row');expect(layout.inputWidth).toBe(20);expect(layout.height).toBeLessThan(60);
  }
  if(id==='typography'){
   const face=page.getByLabel('Appearance font',{exact:true});await face.selectOption('editorial');await expect.poll(()=>page.locator('.st-kite h1').evaluate(el=>getComputedStyle(el).fontFamily)).toContain('Georgia');await page.screenshot({path:`${root}/typography-custom-${tone}-${width}.png`,animations:'disabled'});await face.selectOption('preset');
  }
 }
 expect(errors).toEqual([]);await reference?.close();
});
for(const width of [390,1440])for(const state of ['empty','denied','failed','partial'] as const)test(`ARC instrument read state ${state} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await openStudio(page,'light');await page.route('**/api/v1/kite/option-chain?*',route=>route.fulfill(state==='partial'?{json:{...optionChainReview(),chain:{'2026-12-24':[{...optionChainReview().chain['2026-12-24'][0],put:null}]}}}:state==='empty'?{json:{...optionChainReview(),expiries:[],chain:{}}}:{status:state==='denied'?403:503,json:{detail:'Isolated chain read state'}}));await instrument(page);
 const tabs=page.getByRole('tablist',{name:'Instrument views'});
 for(const label of ['Option chain','OI Change','Open Interest']){await tabs.getByRole('tab',{name:new RegExp('^'+label)}).click();const message=page.locator('.su-instrument-pane .su-read-state');if(state==='partial'&&label==='Option chain'){await expect(page.locator('.su-option-chain')).toContainText('Some option-chain fields are unavailable.');await page.screenshot({path:`${root}/instrument-partial-chain-${width}.png`,animations:'disabled'});continue;}await expect(message).toBeVisible();if(state==='partial')await expect(message).toContainText('Some option-chain fields are unavailable.');else if(state==='empty')await expect(message).toContainText('No records');else if(state==='denied')await expect(message).toContainText('Access unavailable');else await expect(message).toContainText('unavailable');await expect(page.locator('.su-instrument-pane').getByText('sample',{exact:true})).not.toBeVisible();await page.screenshot({path:`${root}/instrument-${label.replaceAll(' ','-')}-${state}-${width}.png`,animations:'disabled'});}
});
