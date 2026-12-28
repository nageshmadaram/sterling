import {openStudio,nav} from './fixtures/arcNativeReview';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {compareDesignView} from './studio-reference/compare.mjs';
import {mkdir,writeFile} from 'node:fs/promises';
import {test,expect} from '@playwright/test';
const sections=['account','github','truedata','diagnostics','feedTest','mode','manualRules','autoRules','engine','gammaMove','snapback','emaTrend','apex','stepup','priceRules','markets','notifications','push','alertChannels','dataLake','experience','featureVersions'];
const root='test-results/arc-remaining';
const designIds:Record<string,string>={
 ...Object.fromEntries(Object.entries({account:'broker-accounts',github:'github-connection',truedata:'truedata',diagnostics:'feed-checklist',feedTest:'feed-test',mode:'trading-config',manualRules:'manual-rules',autoRules:'algo-rules',engine:'supertrend-settings',gammaMove:'gamma-settings',snapback:'snapback-settings',emaTrend:'ema-settings',apex:'apex-settings',stepup:'stepup-settings',priceRules:'price-rule-settings',markets:'market-settings',notifications:'telegram',push:'push',alertChannels:'alert-channels',dataLake:'storage',experience:'appearance',featureVersions:'feature-versions'}).map(([k,v])=>['settings-'+k,v])),
 'settings-gamma-dirty':'gamma-settings','settings-gamma-fields':'gamma-settings',
 'stepup-tool-universe':'stepup-universe','stepup-tool-live':'stepup-next','stepup-tool-legacy-history':'stepup-history','stepup-tool-unified-history':'stepup-history','stepup-tool-paper':'stepup-paper',
 'market-bids':'bids','market-funds':'funds','market-mutual-funds':'mutual-funds','market-alerts':'alerts','market-backtest':'backtest','market-data':'market-data','market-operations':'operations','market-price-rules':'price-rules',
 'order-orders':'orders','order-gtt':'gtt','order-baskets':'baskets','order-sip':'mutual-funds','order-alerts':'alerts','data-home':'data','task-home':'todo',
 'pcr-extended-signals':'pcr-signals','pcr-positioning':'pcr-positioning','pcr-data-coverage':'pcr-coverage','pcr-replay-studies':'pcr-replay',
 'research-strategy-research':'backtest','research-historical-runs':'backtest-runs','research-execution-evidence':'execution-evidence',
 'account-overview':'profile','account-profile':'profile','account-appearance':'appearance','account-navigation':'navigation','account-security':'profile','account-sessions':'profile'
};
for(const width of [390,1440])for(const tone of ['light','dark'])test(`Remaining ARC native surfaces ${tone} ${width}`,async({page})=>{
 test.setTimeout(480000);await page.setViewportSize({width,height:width===390?844:900});await openStudio(page,tone);const referencePage=process.env.ARC_DESIGN_ATLAS?await page.context().newPage():undefined;const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));const reports:unknown[]=[];
 await mkdir(root,{recursive:true});
 async function capture(id:string,designId=designIds[id]){
  await page.waitForTimeout(140);await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.locator('.st-settings-editor').evaluateAll(items=>items.forEach(el=>el.scrollTop=0));
  const record=await page.locator('.stellar-app').evaluate(el=>{const visible=(n:Element)=>!!n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden';return {overflow:el.scrollWidth-el.clientWidth,title:[...el.querySelectorAll('h1,h2')].filter(visible).map(n=>n.textContent),controls:[...el.querySelectorAll('button,input,select,summary')].filter(visible).map(n=>({name:n.getAttribute('aria-label')||n.textContent?.slice(0,70),height:n.getBoundingClientRect().height})),blank:!el.textContent?.trim(),typeAudit:[...el.querySelectorAll('h1,h2,h3,p,label,summary,span,td,th,button')].filter(n=>visible(n)&&n.getBoundingClientRect().top<innerHeight&&n.getBoundingClientRect().bottom>0&&[...n.childNodes].some(c=>c.nodeType===Node.TEXT_NODE&&c.textContent?.trim())).filter(n=>Number(getComputedStyle(n).fontWeight)>500).map(n=>({text:n.textContent?.trim().slice(0,100),weight:getComputedStyle(n).fontWeight,className:n.className})).slice(0,80)};});
  if(width===1440&&id.startsWith('settings-')){const geometry=await page.locator('.kite-settings-layout').evaluate(el=>{const nav=el.querySelector('nav')!.getBoundingClientRect(),editor=el.querySelector('.st-settings-editor')!.getBoundingClientRect();return {display:getComputedStyle(el).display,y:Math.abs(nav.top-editor.top),gap:editor.left-nav.right};});expect.soft(geometry.display,id+' settings columns').toBe('grid');expect.soft(geometry.y,id+' settings alignment').toBeLessThanOrEqual(1);expect.soft(geometry.gap,id+' settings spacing').toBeGreaterThanOrEqual(20);}
  let comparison; if(referencePage&&designId){comparison=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${designId}&theme=${tone}&state=${id==='settings-gamma-dirty'?'dirty':'ready'}`,width,height:width===390?844:900,dest:`${root}/pairs/${id}-${tone}-${width}`,referencePage});}
  if(comparison)for(const key of ['fontSize','fontWeight','x'] as const)expect.soft(comparison.actual[key],`${id}: heading ${key}`).toBe(comparison.design[key]);
  reports.push({id,designId:designId||null,comparison,width,tone,...record});console.log(`${width} ${tone} ${id}`);await writeFile(`${root}/report-${tone}-${width}.json`,JSON.stringify({reports,errors},null,2));await page.screenshot({path:`${root}/${id}-${tone}-${width}.png`,animations:'disabled'});expect.soft(record.overflow,id).toBeLessThanOrEqual(1);expect.soft(record.blank,id).toBe(false);
 }
 await nav(page,'connect');await expect(page.locator('.kite-settings-hub')).toBeVisible();
 for(const section of sections){await page.evaluate(section=>dispatchEvent(new CustomEvent('kite-connect-section',{detail:section})),section);await expect(page.locator(`.settings-editor[data-section="${section}"]`)).toBeVisible();await capture('settings-'+section);
  if(section==='gammaMove'){
   const engine=page.getByRole('switch',{name:/Gamma Unwind.*engine/});await engine.click();const draft=page.getByRole('region',{name:'Unsaved settings changes'});await expect(draft).toBeVisible();await capture('settings-gamma-dirty');
   await draft.getByRole('button',{name:'Discard draft',exact:true}).click();await expect(draft).not.toBeVisible();
   const first=page.locator('.sk-settings-group').filter({has:page.getByText('Execution adapter',{exact:true})});if(await first.count()){await first.evaluate(el=>(el as HTMLDetailsElement).open=true);await capture('settings-gamma-fields');}
  }
  if(section==='stepup'){
   const tools=page.getByLabel('StepUp tools',{exact:true});if(await tools.count())for(const value of ['universe','live','legacy-history','unified-history','paper']){await tools.selectOption(value);await capture('stepup-tool-'+value);}
  }
 }
 await nav(page,'more');const more=page.getByRole('tablist',{name:'Additional account sections'});await expect(more).toBeVisible();
 for(const title of ['Bids','Funds','Mutual Funds','Alerts','Backtest','Data','Operations','Price Rules']){await nav(page,'more');await expect(more).toBeVisible();await more.getByRole('tab',{name:title,exact:true}).click();await capture('market-'+title.toLowerCase().replaceAll(' ','-'));}
 await nav(page,'orders');const orders=page.getByRole('tablist',{name:/Order sections/});
 await expect(orders).toBeVisible();for(const tab of await orders.getByRole('tab').all()){const name=await tab.innerText();await tab.click();await capture('order-'+name.toLowerCase().replaceAll(' ','-'));}
 await nav(page,'data');await expect(page.locator('.st-kite h1')).toHaveText('Data');await capture('data-home');
 await nav(page,'todo');await expect(page.locator('.st-kite h1')).toHaveText('To-do');await capture('task-home');
 await nav(page,'pcr');await expect(page.getByLabel('PCR version',{exact:true})).toBeVisible();await page.getByLabel('PCR version',{exact:true}).selectOption('extended');await expect(page.getByRole('button',{name:'Analysis',exact:true})).toBeVisible();await capture('pcr-extended-signals');
 await page.getByRole('button',{name:'Analysis',exact:true}).click();await expect(page.getByRole('region',{name:'Extended PCR analysis'})).toBeVisible();
 for(const name of ['Positioning','Data coverage','Replay / Studies']){await page.getByRole('navigation',{name:'PCR workspace views'}).getByRole('button',{name,exact:true}).click();await capture('pcr-'+name.toLowerCase().replaceAll(/[^a-z]+/g,'-'));}

 for(const [label,id] of [['Chronological batch comparison','pcr-batch'],['Frozen research studies','pcr-frozen'],['Comparative strike research','pcr-comparison']]){
  await page.getByRole('button',{name:label,exact:true}).click();await capture(id,id);await page.getByRole('button',{name:'Back to sampled replay',exact:true}).click();
 }
 await nav(page,'backtest');await expect(page.locator('.st-kite h1')).toHaveText('Backtest');
 for(const name of ['Strategy research','Historical runs','Execution evidence']){const tab=page.getByRole('tab',{name,exact:true});if(await tab.count()){await tab.click();await capture('research-'+name.toLowerCase().replaceAll(' ','-'));}}

 for(const [id,design] of [['astro','astro'],['help','help'],['changelog','release-notes']]){await nav(page,id);await capture('utility-'+id,design);}
 for(const id of ['watchlist','terminal','replay']){await nav(page,'dashboard');await page.evaluate(id=>dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:id})),id);await capture('workspace-'+id,id);}
 await nav(page,'dashboard');await expect(page.locator('.st-kite h1')).toHaveText('Overview');
 const navigation=width===390?page.getByRole('navigation',{name:'Mobile navigation'}):page.getByRole('complementary',{name:'Workspace navigation'});await navigation.getByRole('button',{name:'Signals',exact:true}).click();
 const engines=page.getByRole('tablist',{name:'Signal engine'});await expect(engines).toBeVisible();
 const labels=await engines.getByRole('tab').evaluateAll(items=>items.map(e=>e.getAttribute('aria-label')!));
 for(let i=0;i<labels.length;i++){await engines.getByRole('tab',{name:labels[i],exact:true}).click();await capture('strategy-'+i,(/gamma/i.test(labels[i])?'gamma':/snapback/i.test(labels[i])?'snapback':/ema/i.test(labels[i])?'ema':/apex/i.test(labels[i])?'apex':/stepup/i.test(labels[i])?'stepup-php':/gti/i.test(labels[i])?'gti':'supertrend'));}
 for(const section of ['overview','profile','appearance','navigation','security','sessions']){await page.evaluate(section=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section}})),section);await expect(page.locator('.profile-panel')).toBeVisible();await capture('account-'+section);await page.keyboard.press('Escape');await expect(page.locator('.profile-panel')).not.toBeVisible();}
 await writeFile(`${root}/report-${tone}-${width}.json`,JSON.stringify({reports,errors},null,2));expect(errors).toEqual([]);await referencePage?.close();
});

for(const width of [390,1440])for(const variant of ['loading','denied','failed'] as const)test(`ARC settings read state ${variant} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});const gate=await openStudio(page,'light',variant);
 await nav(page,'connect');await expect(page.locator('.kite-settings-hub')).toBeVisible();await page.evaluate(()=>dispatchEvent(new CustomEvent('kite-connect-section',{detail:'gammaMove'})));
 const state=page.locator('.su-read-state');await expect(state).toBeVisible();
 if(variant==='loading')await expect(state).toContainText('Loading Gamma Unwind settings');else if(variant==='denied')await expect(state).toContainText('Access unavailable');else await expect(state).toContainText('Gamma Unwind settings unavailable');
 await expect(page.locator('.sk-engine-power')).not.toBeVisible();await expect(page.locator('.sk-config-field')).not.toBeVisible();
 await page.screenshot({path:`${root}/gamma-${variant}-${width}.png`,animations:'disabled'});gate.release();
});

for(const width of [390,1440])test(`ARC instrument tabs and native chart dialogs ${width}`,async({page})=>{
 test.setTimeout(90000);const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));await page.setViewportSize({width,height:width===390?844:900});await openStudio(page,'light');await nav(page,'positions');
 await page.getByRole('button',{name:'More actions for ALPHA',exact:true}).click();await page.getByRole('menuitem',{name:'Chart',exact:true}).click();
 const pane=page.locator('.su-instrument-pane');await expect(pane).toBeVisible();const tabs=pane.getByRole('tablist',{name:'Instrument views'});await expect(tabs).toBeVisible();
 const chartTab=tabs.getByRole('tab',{name:'Chart',exact:true});await chartTab.focus();await page.keyboard.press('ArrowRight');await expect(tabs.getByRole('tab',{name:'Option chain',exact:true})).toBeFocused();await expect(tabs.getByRole('tab',{name:'Option chain',exact:true})).toHaveAttribute('aria-selected','true');await page.keyboard.press('Home');await expect(chartTab).toHaveAttribute('aria-selected','true');
 const canvas=pane.locator('canvas').first();await expect(canvas).toBeVisible();await canvas.evaluate(el=>el.setAttribute('data-review-owner','original'));
 const toolbar=pane.getByRole('toolbar',{name:'Chart tools',exact:true});
 const cases=[['Indicators','Indicators',false],['Compare symbol','Compare symbols',false],['Chart settings','Chart settings',false],['Chart templates','Chart templates',true],['Go to date / Bar Replay','Go to date / Bar Replay',true],['Indicator settings','Indicators',true]] as const;
 for(const [trigger,name,more] of cases){
  if(more)await toolbar.getByRole('button',{name:'More chart controls',exact:true}).click();
  const button=more?page.getByRole('dialog',{name:'Chart controls',exact:true}).getByRole('button',{name:trigger,exact:true}):toolbar.getByRole('button',{name:trigger,exact:true});await button.click();const dialog=page.getByRole('dialog',{name,exact:true});await expect(dialog).toBeVisible();await expect(dialog).toHaveAttribute('aria-modal','true');
  await page.keyboard.press('Tab');expect(await dialog.evaluate(el=>el.contains(document.activeElement))).toBe(true);const box=await dialog.boundingBox();expect(box!.x).toBeGreaterThanOrEqual(0);expect(box!.x+box!.width).toBeLessThanOrEqual(width+1);if(width===390)await expect.poll(()=>dialog.evaluate(el=>el.getBoundingClientRect().width)).toBeCloseTo(width,0);
  if(trigger==='Indicator settings'){
   // Adding/removing a study intentionally updates series. Check the native editor, then restore it.
   await dialog.getByTitle('Add another instance',{exact:true}).first().click();const instance=dialog.locator('.su-chart-indicator-row').last();await expect(instance).toBeVisible();await instance.scrollIntoViewIfNeeded();expect(await instance.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1);await page.screenshot({path:`${root}/chart-indicator-instance-${width}.png`,animations:'disabled'});await instance.getByTitle('Remove instance',{exact:true}).click();await expect(instance).not.toBeVisible();await canvas.evaluate(el=>el.setAttribute('data-review-owner','original'));
  }
  await page.screenshot({path:`${root}/chart-dialog-${trigger.replaceAll(/[^a-z]+/gi,'-')}-${width}.png`,animations:'disabled'});
  await page.keyboard.press('Escape');await expect(dialog).not.toBeVisible();await expect(more?toolbar.getByRole('button',{name:'More chart controls',exact:true}):button).toBeFocused();await expect(canvas).toHaveAttribute('data-review-owner','original');
 }
 await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));const appearance=page.getByRole('region',{name:'UI version settings'});await expect(appearance).toBeVisible();await appearance.getByLabel('Studio palette').selectOption('dark');await page.getByLabel('Appearance font',{exact:true}).selectOption('editorial');await page.keyboard.press('Escape');
 await expect(canvas).toHaveAttribute('data-review-owner','original');await expect.poll(()=>canvas.evaluate(el=>{const families:string[]=[];let owner=el.parentElement;while(owner){families.push(getComputedStyle(owner).fontFamily);if(owner.classList.contains('sterling-zerodha-chart'))break;owner=owner.parentElement;}return families.join('|');})).toContain('Georgia');await expect.poll(()=>pane.locator('.sterling-zerodha-chart').evaluate(el=>{const css=getComputedStyle(el);return css.getPropertyValue('--chart-bg').trim()===css.getPropertyValue('--su-paper').trim();})).toBe(true);await page.screenshot({path:`${root}/instrument-dark-${width}.png`,animations:'disabled'});
 for(const count of [2,4,1]){
  await toolbar.getByRole('button',{name:'More chart controls',exact:true}).click();await page.getByRole('dialog',{name:'Chart controls',exact:true}).getByRole('button',{name:'Chart layout',exact:true}).click();
  const grid=pane.getByRole('group',{name:'Chart grid',exact:true});if(count===1){await expect(grid).not.toBeVisible();await expect(pane.locator('canvas').first()).toBeVisible();}else{await expect(grid).toBeVisible();await expect(grid.locator('[data-arc-surface="chart-pane"]')).toHaveCount(count);await expect(grid.locator('canvas').first()).toBeVisible();if(width===390){const first=await grid.locator('[data-arc-surface="chart-pane"]').first().locator('..').boundingBox();expect(first!.width).toBeGreaterThan(300);expect(first!.height).toBeGreaterThanOrEqual(260);}
   if(count===4){const gridCanvas=grid.locator('canvas').first();await gridCanvas.evaluate(el=>el.setAttribute('data-grid-owner','original'));await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));const preferences=page.getByRole('region',{name:'UI version settings'});await expect(preferences).toBeVisible();await preferences.getByLabel('Studio palette').selectOption('light');await page.keyboard.press('Escape');await expect(gridCanvas).toHaveAttribute('data-grid-owner','original');}
  }
  await page.screenshot({path:`${root}/chart-layout-${count}-${width}.png`,animations:'disabled'});
 }
 if(width===390){await pane.getByRole('button',{name:'Close instrument view',exact:true}).click();await expect(pane).not.toBeVisible();await expect(page.getByRole('button',{name:'More actions for ALPHA',exact:true})).toBeVisible();}expect(errors).toEqual([]);
});
for(const width of [320,768])test(`ARC narrow and tablet layout ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});await openStudio(page,'light');
 for(const id of ['dashboard','positions','orders','connect','pcr','backtest','data','todo']){await nav(page,id);await page.waitForTimeout(220);expect(await page.locator('.stellar-app').evaluate(el=>el.scrollWidth-el.clientWidth),id).toBeLessThanOrEqual(1);await page.screenshot({path:`${root}/responsive-${id}-${width}.png`,animations:'disabled'});}
});
for(const width of [390,1440])test(`ARC connected utility access states ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await openStudio(page,'light');const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 for(const [name,url] of [['pull-requests','/github?view=prs'],['release-tracker','/github?view=tracker'],['release-control','/github?view=control'],['github-connection','/github?view=setup'],['people','/administration']]){
  await page.goto(url);await expect(page.locator('.github-workspace,.administration,.workspace-state,.workspace-access-state').first()).toBeVisible();await page.waitForTimeout(300);expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),name).toBeLessThanOrEqual(1);await page.screenshot({path:`${root}/utility-access-${name}-${width}.png`,animations:'disabled'});
 }
 expect(errors).toEqual([]);
});
for(const width of [390,1440])for(const tone of ['light','dark'])test(`ARC settings field geometry ${tone} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await openStudio(page,tone);await nav(page,'connect');await expect(page.locator('.kite-settings-hub')).toBeVisible();await page.evaluate(()=>dispatchEvent(new CustomEvent('kite-connect-section',{detail:'gammaMove'})));
 const field=page.getByRole('spinbutton',{name:'Execution lots',exact:true});await expect(field).toBeVisible();const geometry=await field.evaluate(el=>{const r=el.getBoundingClientRect(),s=getComputedStyle(el);return {height:r.height,width:r.width,fontSize:s.fontSize};});
 expect(geometry.height).toBeGreaterThanOrEqual(44);expect(geometry.width).toBeGreaterThanOrEqual(200);if(width===390)expect(geometry.fontSize).toBe('16px');
 await page.screenshot({path:`${root}/field-geometry-${tone}-${width}.png`,animations:'disabled'});await test.info().attach('field-geometry',{body:JSON.stringify(geometry),contentType:'application/json'});
});
for(const width of [390,1440])test(`ARC settings pending and rejected save retains draft ${width}`,async({page})=>{
 test.setTimeout(45000);
 await page.setViewportSize({width,height:width===390?844:900});await openStudio(page,'light');let release=()=>{},writes=0;const gate=new Promise<void>(r=>release=r);
 await page.route('**/api/v1/config/gamma-move',async route=>{if(route.request().method()==='GET')return route.fallback();writes++;await gate;return route.fulfill({status:503,json:{detail:'Isolated save rejection; no settings changed'}}).catch(()=>{});});
 try{
  await nav(page,'connect');await expect(page.locator('.kite-settings-hub')).toBeVisible();await page.evaluate(()=>dispatchEvent(new CustomEvent('kite-connect-section',{detail:'gammaMove'})));const power=page.getByRole('switch',{name:/Gamma Unwind.*engine/});await expect(power).toBeChecked();await power.click();const bar=page.getByRole('region',{name:'Unsaved settings changes'});await expect(bar).toBeVisible();
  await bar.getByRole('button',{name:'Apply changes',exact:true}).click();await expect(bar).toContainText('Saving');await expect(bar.getByRole('button',{name:'Discard draft',exact:true})).toBeDisabled();await page.screenshot({path:`${root}/settings-saving-${width}.png`,animations:'disabled'});release();
  await expect(bar).toContainText('Unsaved changes');await expect(page.getByText('Save failed',{exact:true}).first()).toBeVisible();await expect(power).not.toBeChecked();await expect(page.locator('.sk-engine-power')).toContainText('RUNNING');const notice=page.locator('.kite-notification-toast').filter({hasText:'Save failed'});await expect(notice).toContainText('Settings were not confirmed saved.');await expect(notice).not.toContainText('Check the order status');const noticeBox=await notice.boundingBox(),barBox=await bar.boundingBox();expect(noticeBox!.y+noticeBox!.height).toBeLessThanOrEqual(barBox!.y-1);await page.screenshot({path:`${root}/settings-save-failed-${width}.png`,animations:'disabled'});
  await bar.getByRole('button',{name:'Discard draft',exact:true}).click();await expect(bar).not.toBeVisible();await expect(power).toBeChecked();expect(writes).toBe(1);
 }finally{release();}
});
