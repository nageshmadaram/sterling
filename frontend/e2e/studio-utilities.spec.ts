import {test,expect} from '@playwright/test';
import {mkdir,writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {openStudio,nav} from './fixtures/arcNativeReview';
import {compareDesignView} from './studio-reference/compare.mjs';
const root='test-results/arc-utilities';
const stamp=Date.parse('2026-12-23T06:30:00Z');
const task={id:'review-task',title:'Review mobile spacing',details:'Keep the source fields and saved values.',topic:'Design',status:'next',source:'user',position:1,created_ms:stamp,updated_ms:stamp,done_ms:null,archived:false};
const exception={...task,id:'review-exception',title:'Review remaining layout checks',topic:'Overridden Rules',source:'ai'};
for(const width of [390,1440])for(const tone of ['light','dark'])test(`ARC task views and editor ${tone} ${width}`,async({page})=>{
 const height=width===390?844:900;await page.setViewportSize({width,height});await openStudio(page,tone);
 let writes=0;const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/api/v1/todo**',route=>{
  if(route.request().method()!=='GET'){writes++;return route.fulfill({status:503,json:{detail:'Isolated review: no task saved'}});}
  return route.fulfill({json:route.request().url().includes('/history')?{events:[{id:1,item_id:task.id,ts_ms:stamp,actor:'user',kind:'created',title:task.title,changes:{status:'next',topic:'Design'}}]}:{items:[task,exception],topics:['Design','Overridden Rules']}});
 });
 await nav(page,'todo');const workspace=page.getByRole('region',{name:'To-do',exact:true});await expect(workspace).toBeVisible();await expect(workspace.getByText(task.title,{exact:true})).toBeVisible();
 const reference=process.env.ARC_DESIGN_ATLAS?await page.context().newPage():undefined;const reports:unknown[]=[];await mkdir(root,{recursive:true});
 async function capture(id:string,designId:string){
  await page.waitForTimeout(120);const overflow=await page.locator('.stellar-app').evaluate(el=>el.scrollWidth-el.clientWidth);expect(overflow,id).toBeLessThanOrEqual(1);
  let comparison;if(reference)comparison=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${designId}&theme=${tone}`,width,height,dest:`${root}/pairs/${id}-${tone}-${width}`,referencePage:reference});
  reports.push({id,designId,width,tone,comparison,overflow});await writeFile(`${root}/report-${tone}-${width}.json`,JSON.stringify({reports,errors},null,2));await page.screenshot({path:`${root}/${id}-${tone}-${width}.png`,animations:'disabled'});
 }
 await expect(workspace.getByLabel('New to-do',{exact:true})).not.toBeVisible();await capture('todo-plan','todo');
 const row=workspace.locator('.td-item').filter({has:page.getByText(task.title,{exact:true})});await row.getByRole('button',{name:task.title,exact:true}).click();await expect(row.getByText(task.details,{exact:true})).toBeVisible();await capture('todo-details','todo');
 await row.getByRole('button',{name:`Actions for ${task.title}`,exact:true}).click();await capture('todo-actions','overlay-task-actions');await row.getByRole('button',{name:'Edit',exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'Edit task',exact:true});await expect(dialog).toBeVisible();await expect(dialog).toHaveAttribute('aria-modal','true');const backdrop=await dialog.locator('..').evaluate(el=>({position:getComputedStyle(el).position,width:el.getBoundingClientRect().width,height:el.getBoundingClientRect().height}));expect(backdrop.position).toBe('fixed');expect(backdrop.width).toBe(width);expect(backdrop.height).toBe(height);await dialog.getByLabel('Title',{exact:true}).fill('Draft remains local');await expect(dialog.getByLabel('Details',{exact:true})).toHaveValue(task.details);
 await page.keyboard.press('Tab');expect(await dialog.evaluate(el=>el.contains(document.activeElement))).toBe(true);const box=await dialog.boundingBox();expect(box!.x).toBeGreaterThanOrEqual(0);expect(box!.x+box!.width).toBeLessThanOrEqual(width+1);if(width===390)await expect.poll(()=>dialog.evaluate(el=>el.getBoundingClientRect().width)).toBeCloseTo(width,0);
 const heading=await dialog.getByRole('heading',{name:'Edit task',exact:true}).boundingBox(),field=await dialog.getByLabel('Title',{exact:true}).boundingBox();expect(Math.abs(heading!.x-field!.x)).toBeLessThanOrEqual(1);expect(field!.height).toBeGreaterThanOrEqual(48);await capture('todo-editor','overlay-task-editor');await page.keyboard.press('Escape');await expect(dialog).not.toBeVisible();await expect(row.getByRole('button',{name:`Actions for ${task.title}`,exact:true})).toBeFocused();await expect(row.getByRole('button',{name:task.title,exact:true})).toBeVisible();expect(writes).toBe(0);
 await workspace.locator('.td-plan>.su-context-disclosure>summary').click();const form=workspace.getByRole('form',{name:'Add a to-do',exact:true});await form.getByLabel('New to-do',{exact:true}).fill('Local review draft');await form.getByRole('button',{name:'Add details',exact:true}).click();await form.getByLabel('Details',{exact:true}).fill('Source draft survives a failed save.');await capture('todo-composer','overlay-task-editor');
 await form.getByRole('button',{name:'Add',exact:true}).click();await expect(form.getByRole('alert')).toContainText('no task saved');await expect(form.getByLabel('New to-do',{exact:true})).toHaveValue('Local review draft');await expect(form.getByLabel('Details',{exact:true})).toHaveValue('Source draft survives a failed save.');expect(writes).toBe(1);await capture('todo-save-failed','todo');
 await workspace.getByRole('radio',{name:'History',exact:true}).click();await expect(page.locator('.st-kite h1')).toHaveText('To-do · History');await expect(workspace.locator('.td-timeline')).toContainText(task.title);await capture('todo-history','todo-history');
 await workspace.getByRole('radio',{name:/^Rule exceptions/}).click();await expect(page.locator('.st-kite h1')).toHaveText('Rule exceptions');await expect(workspace.getByText(exception.title,{exact:true})).toBeVisible();await capture('todo-exceptions','rule-exceptions');expect(writes).toBe(1);expect(errors).toEqual([]);await reference?.close();
});

for(const width of [390,1440])for(const tone of ['light','dark'])test(`ARC replay controls and native menus ${tone} ${width}`,async({page})=>{
 const height=width===390?844:900,output='test-results/arc-replay';await page.setViewportSize({width,height});await openStudio(page,tone);let writes=0;page.on('request',request=>{if(request.method()!=='GET'&&/replay/.test(request.url()))writes++;});
 await nav(page,'dashboard');await page.evaluate(()=>dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'replay'})));const replay=page.getByRole('region',{name:'Market replay',exact:true});await expect(replay).toBeVisible();await expect(replay.getByText('No session loaded',{exact:true})).toBeVisible();
 const reports:unknown[]=[],errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));const reference=process.env.ARC_DESIGN_ATLAS?await page.context().newPage():undefined;await mkdir(output,{recursive:true});
 async function capture(id:string,designId:string){
  await page.waitForTimeout(120);const overflow=await page.locator('.stellar-app').evaluate(el=>el.scrollWidth-el.clientWidth);expect(overflow,id).toBeLessThanOrEqual(1);let comparison;
  if(reference)comparison=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${designId}&theme=${tone}`,width,height,dest:`${output}/pairs/${id}-${tone}-${width}`,referencePage:reference});
  reports.push({id,designId,width,tone,comparison,overflow});await writeFile(`${output}/report-${tone}-${width}.json`,JSON.stringify({reports,errors},null,2));await page.screenshot({path:`${output}/${id}-${tone}-${width}.png`,animations:'disabled'});
 }
 await capture('replay-idle','replay');expect(await replay.locator('.rd-ticks').evaluate(el=>getComputedStyle(el).color)).toBe(tone==='dark'?'rgb(169, 181, 171)':'rgb(104, 114, 104)');
 const controls=replay.locator('.rd-session-row>.rd-inline-drop-btn');await expect(controls).toHaveCount(4);const geometry=await controls.evaluateAll(items=>items.map(el=>{const r=el.getBoundingClientRect();return {x:r.x,right:r.right,height:r.height,weight:getComputedStyle(el.querySelector('.rd-inline-drop-value')!).fontWeight};}));for(const c of geometry){expect(c.x).toBeGreaterThanOrEqual(0);expect(c.right).toBeLessThanOrEqual(width);expect(c.height).toBeGreaterThanOrEqual(44);expect(c.weight).toBe('400');}
 for(const [trigger,label,design] of [['replay-speed-trigger','Select replay speed','overlay-replay-options'],['replay-session-trigger','Select session date','overlay-replay-filters'],['replay-hours-trigger','Select market hours','overlay-replay-filters'],['replay-strategy-trigger','Select strategies','overlay-replay-filters'],['replay-sizing-trigger','Position sizing','overlay-replay-options'],['replay-filters-trigger','Execution and engine settings','overlay-replay-options']]){
  const button=replay.getByTestId(trigger);await button.scrollIntoViewIfNeeded();await button.click();const menu=page.getByRole('dialog',{name:label,exact:true});await expect(menu).toBeVisible();const box=await menu.boundingBox();expect(box!.x).toBeGreaterThanOrEqual(0);expect(box!.x+box!.width).toBeLessThanOrEqual(width);expect(box!.y).toBeGreaterThanOrEqual(0);expect(box!.y+box!.height).toBeLessThanOrEqual(height+1);await page.keyboard.press('Tab');expect(await menu.evaluate(el=>el.contains(document.activeElement))).toBe(true);await capture(trigger,design);await page.keyboard.press('Escape');await expect(menu).not.toBeVisible();await expect(button).toBeFocused();await expect(replay).toBeVisible();
 }
 expect(writes).toBe(0);expect(errors).toEqual([]);await reference?.close();
});
