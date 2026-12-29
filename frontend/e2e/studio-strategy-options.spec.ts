import {test,expect} from '@playwright/test';
import {openStudio,nav} from './fixtures/arcNativeReview';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {compareDesignView} from './studio-reference/compare.mjs';
for(const layout of ['classic','new'] as const)for(const width of [320,390,768,1440])for(const tone of width===390?['light','dark']:['light'])test(`strategy options ${layout} ${tone} ${width}`,async({page})=>{
 const height=900;await page.setViewportSize({width,height});let writes=0;const errors:string[]=[];
 page.on('pageerror',e=>errors.push(e.message));
 await openStudio(page,tone,'ready',layout,async()=>{
  await page.route('**/api/v1/config/snapback/snapshot**',route=>route.fulfill({json:{config:{enabled:true,trading_mode:'swing'},scanned:200,rows:[],positions:[],warnings:[],failures:[],scanning:false,capabilities:{auto_execution:{available:false,session:['Market closed'],reason:'Safe mode is engaged.'},manual_execution:{single_leg:false,reason:'Safe mode is engaged.'}}}}));
  await page.route('**/api/v1/config/snapback/history**',route=>route.fulfill({json:{signals:[],count:0,sessions:30}}));
 });
 page.on('request',r=>{if(!['GET','HEAD','OPTIONS'].includes(r.method())&&r.url().includes('/api/')&&!['/api/v1/auth/preferences','/api/v1/ema-trend/scan'].includes(new URL(r.url()).pathname))writes++;});
 await nav(page,'dashboard');await page.evaluate(()=>dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'signals'})));
 const dest=resolve(process.env.ARC_OPTIONS_CAPTURE||'/tmp/arc-strategy-options-review',`${layout}-${width}${tone==='dark'?'-dark':''}`);await mkdir(dest,{recursive:true});const reference=await page.context().newPage();const reports:unknown[]=[];
 for(const [name,id] of [['Gamma Unwind','gamma'],['Snapback','snapback'],['EMA Trend','ema']]){
  await page.getByRole('tablist',{name:'Signal engine',exact:true}).getByRole('tab',{name:new RegExp(name)}).click();
  const trigger=page.getByRole('button',{name:id==='gamma'?'Gamma history and coverage':`${name} options`,exact:true});await expect(trigger).toBeVisible();
  reports.push(await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${id}&theme=${tone}`,width,height,dest:`${dest}/${id}-board`,referencePage:reference}));
  const status=page.getByRole('region',{name:`${name} status`,exact:true});
  const statusBox=(await status.boundingBox())!;const triggerBox=(await trigger.boundingBox())!;expect(triggerBox.y).toBeGreaterThanOrEqual(statusBox.y);expect(triggerBox.y+triggerBox.height).toBeLessThanOrEqual(statusBox.y+statusBox.height+1);
  expect(await status.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1);
  if(width<=900){const filter=page.getByRole('button',{name:'View filters',exact:true});await filter.click();await expect(page.getByRole('button',{name:'Hide filters',exact:true})).toBeVisible();await expect(page.getByRole('switch',{name:'TODAY ONLY',exact:true})).toBeVisible();await page.getByRole('button',{name:'Hide filters',exact:true}).click();}
  if(id==='snapback'){
   const colors=await page.getByText('New entries are unavailable. Safe mode is engaged.',{exact:true}).evaluate(el=>{let parent:Element|null=el;let background='';while(parent){background=getComputedStyle(parent).backgroundColor;if(background!=='rgba(0, 0, 0, 0)'&&background!=='transparent')break;parent=parent.parentElement;}return {ink:getComputedStyle(el).color,background};});
   const luminance=(value:string)=>{const rgb=value.match(/[\d.]+/g)!.slice(0,3).map(Number).map(v=>{v/=255;return v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4;});return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;};const a=luminance(colors.ink),b=luminance(colors.background);expect((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toBeGreaterThanOrEqual(4.5);
  }
  await trigger.click();const dialog=page.getByRole('dialog',{name:id==='gamma'?'Gamma history and coverage':`${name} options`,exact:true});await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button',{name:'Scan now',exact:true})).toBeVisible();await expect(dialog.getByRole('button',{name:'Close strategy options',exact:true})).toBeFocused();
  const box=(await dialog.boundingBox())!;expect(box.x).toBeGreaterThanOrEqual(0);expect(box.y).toBeGreaterThanOrEqual(0);expect(box.x+box.width).toBeLessThanOrEqual(width+1);expect(box.y+box.height).toBeLessThanOrEqual(height+1);
  expect(await dialog.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1);
  if(id==='snapback'){await dialog.locator('summary',{hasText:'Modes'}).click();await expect(dialog.getByRole('group',{name:'Snapback scan modes'})).toBeVisible();}
  await page.screenshot({path:`${dest}/${id}-options.png`});await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0);await expect(trigger).toBeFocused();await expect(page.locator('.stellar-app')).not.toHaveAttribute('inert','');
 }
 await writeFile(`${dest}/report.json`,JSON.stringify({reports,writes,errors},null,2));expect(errors).toEqual([]);expect(writes).toBe(0);await reference.close();
});
