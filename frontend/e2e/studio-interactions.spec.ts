import {readFile} from 'node:fs/promises';
import {test,expect} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {studioGammaFixture} from './fixtures/studioStrategy';
import {mockStellarApp} from './fixtures/stellarFixture';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
async function select(page:import('@playwright/test').Page,edition:'Studio'|'Current'){
 await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));
 const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();
 await picker.getByRole('radio',{name:new RegExp(edition)}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
}
for(const width of [390,1440])test(`Studio bound panels, retained search and notification sheet ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');await page.goto('/kite');await expect(page.locator('.st-history-plot')).toBeVisible();
 await select(page,'Studio');
 const watch=page.locator('.st-region-watchlist');const signals=page.locator('.st-region-signals');
 await expect(watch).toBeVisible();await expect(signals).toBeVisible();
 const search=watch.getByPlaceholder('Search',{exact:true});await expect(search).toBeVisible();
 await search.fill('Retained search');await search.evaluate(el=>el.setAttribute('data-owner','original'));
 const chart=page.getByLabel('Chart period');await chart.selectOption('1m');
 await test.info().attach('heading-typography',{body:JSON.stringify(await page.locator('main h1').first().evaluate(el=>{const s=getComputedStyle(el);return {font:s.font,fontFamily:s.fontFamily,fontStretch:s.fontStretch,transform:s.transform,zoom:s.zoom,text:el.textContent,width:el.getBoundingClientRect().width,rootFont:getComputedStyle(document.documentElement).fontFamily};})),contentType:'application/json'});
 await select(page,'Current');await expect(search).toHaveAttribute('data-owner','original');await expect(search).toHaveValue('Retained search');await expect(chart).toHaveValue('1m');
 await select(page,'Studio');await expect(search).toBeVisible();await expect(search).toHaveAttribute('data-owner','original');await expect(search).toHaveValue('Retained search');await expect(chart).toHaveValue('1m');
 await page.getByRole('button',{name:'Page options',exact:true}).click();
 await page.getByRole('button',{name:/^Notifications/}).click();
 const sheet=page.getByRole('dialog',{name:'Notification centre'});await expect(sheet).toBeVisible();
 await expect(sheet.locator('..')).toHaveAttribute('data-edition','studio');
 await expect.poll(async()=>{const box=await sheet.boundingBox();return box!.x+box!.width;}).toBeLessThanOrEqual(width+1);
 const box=await sheet.boundingBox();expect(box!.x).toBeGreaterThanOrEqual(0);
 await page.keyboard.press('Tab');expect(await sheet.evaluate(el=>el.contains(document.activeElement))).toBe(true);
 await sheet.screenshot({path:`test-results/studio-interactions/notifications-${width}.png`,animations:'disabled'});
 await page.keyboard.press('Escape');await expect(sheet).not.toBeVisible();await expect(page.getByRole('button',{name:/^Notifications/})).toBeFocused();
});

for(const width of [390,1440])test(`Classic edition keeps native owners and saved arrangement ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control','verified',false,'classic');
 await page.goto('/kite?account=appearance');await expect(page.getByRole('region',{name:'UI version settings'})).toBeVisible();
 const picker=page.getByRole('region',{name:'UI version settings'});await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
 const owner=page.locator('.sterling-workspace-shell');await expect(owner).toHaveAttribute('data-edition','studio');await expect(page.locator('html')).toHaveAttribute('data-interface-mode','classic');await expect(owner.locator('.three')).toBeVisible();
 const chart=owner.locator('.kd-market-chart');await expect(chart).toBeVisible();await chart.evaluate(el=>el.setAttribute('data-owner','original'));
 const watch=owner.locator('.sterling-watchlist');const search=watch.getByPlaceholder('Search',{exact:true});await expect(search).toBeVisible();await search.fill('Keep classic query');await search.evaluate(el=>el.setAttribute('data-owner','original'));
 const appearance=await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'));const arrangement=await page.evaluate(()=>localStorage.getItem('sterling:kite-workspace:v2'));
 if(width===390)await page.getByRole('navigation',{name:'Mobile navigation'}).getByRole('button',{name:'Watchlist',exact:true}).click();
 else await page.getByRole('complementary',{name:'Workspace navigation'}).getByRole('button',{name:'Watchlist',exact:true}).click();
 await expect(owner).toHaveAttribute('data-studio-view','watchlist');await expect(search).toBeVisible();
 await page.screenshot({path:`test-results/studio-interactions/classic-watchlist-${width}.png`,animations:'disabled'});
 await select(page,'Current');await expect(owner).not.toHaveAttribute('data-edition','studio');await expect(chart).toHaveAttribute('data-owner','original');await expect(search).toHaveValue('Keep classic query');await expect(search).toHaveAttribute('data-owner','original');
 expect(await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'))).toBe(appearance);expect(await page.evaluate(()=>localStorage.getItem('sterling:kite-workspace:v2'))).toBe(arrangement);
});

for(const width of [390,1440])test(`Studio positions keep selection, details and real source fields ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');let orderWrites=0;
 page.on('request',request=>{if(request.method()!=='GET'&&/\/kite\/(orders|gtt)/.test(request.url()))orderWrites++;});
 await page.goto('/kite?page=positions&account=appearance');await expect(page.getByRole('region',{name:'UI version settings'})).toBeVisible();
 const picker=page.getByRole('region',{name:'UI version settings'});await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
 const search=page.getByRole('textbox',{name:'Search positions'});await search.fill('ALPHA');const selected=page.getByRole('checkbox',{name:'Select ALPHA MIS',exact:true});await selected.check();
 const row=page.locator('.pos-row').filter({has:selected});await expect(row.locator('[data-col="qty"]')).toContainText('5');await expect(row.locator('[data-col="pnl"]')).toContainText('240');
 if(width===390){const box=await row.boundingBox();expect(box!.width).toBeLessThanOrEqual(width);await expect.poll(()=>row.evaluate(el=>getComputedStyle(el).display)).toBe('grid');}
 await page.getByRole('button',{name:'More actions for ALPHA',exact:true}).click();const menu=page.getByRole('menu');await expect(menu).toHaveAttribute('data-edition','studio');await menu.getByRole('menuitem',{name:'Info',exact:true}).click();
 const detail=page.getByRole('dialog',{name:'ALPHA',exact:true});await expect(detail).toBeVisible();await expect(detail.locator('..')).toHaveAttribute('data-edition','studio');await page.screenshot({path:`test-results/studio-interactions/position-detail-${width}.png`,animations:'disabled'});await page.getByRole('button',{name:'Close position details',exact:true}).click();
 await expect(selected).toBeChecked();await expect(search).toHaveValue('ALPHA');expect(orderWrites).toBe(0);
 await page.screenshot({path:`test-results/studio-interactions/positions-row-${width}.png`,animations:'disabled'});
 await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.evaluate(()=>scrollTo(0,0));
 await page.screenshot({path:`test-results/studio-interactions/positions-actual-${width}.png`,animations:'disabled'});
 const reference=await page.context().newPage();await reference.setViewportSize({width,height:width===390?844:900});await reference.goto(new URL('./studio-reference/index.html',import.meta.url).href);await reference.evaluate("nav('Positions')");await expect(reference.locator('main h1').first()).toHaveText('Positions');await reference.screenshot({path:`test-results/studio-interactions/positions-reference-${width}.png`,animations:'disabled'});await reference.close();
});

for(const mode of ['new','classic'] as const)for(const width of [390,1440])test(`Studio order partial fill and guarded editor ${mode} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control','verified',false,mode);let writes=0;
 await page.route('**/api/v1/kite/orders**',route=>{
  if(route.request().method()!=='GET'){writes++;return route.fulfill({status:403,json:{detail:'No order writes in UI validation'}});}
  const path=new URL(route.request().url()).pathname;
  return route.fulfill({json:path.endsWith('/history')?[{status:'OPEN',order_timestamp:'2026-12-18 10:00:00'}]:path.endsWith('/trades')?[]:[{order_id:'isolated-order',variety:'regular',tradingsymbol:'ALPHA',exchange:'NSE',transaction_type:'BUY',product:'MIS',quantity:5,filled_quantity:2,average_price:1248,price:1248,order_type:'LIMIT',validity:'DAY',status:'OPEN',order_timestamp:'2026-12-18 10:00:00'}]});
 });
 await page.goto('/kite?page=orders&account=appearance');await expect(page.getByRole('region',{name:'UI version settings'})).toBeVisible();const picker=page.getByRole('region',{name:'UI version settings'});await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
 const row=page.locator('.su-order-row');await expect(row).toBeVisible();await expect(row.locator('[data-col="qty"]')).toHaveText('2/5');await expect(row.locator('[data-col="status"]')).toContainText('OPEN');if(width===390)await expect.poll(()=>row.evaluate(el=>getComputedStyle(el).display)).toBe('grid');
 await row.getByRole('button',{name:/Order history for ALPHA/}).click();await expect(page.getByText('Status history',{exact:true})).toBeVisible();await expect(row.locator('[data-col="qty"]')).toHaveText('2/5');
 await row.getByRole('button',{name:'Modify',exact:true}).click();const editor=page.getByRole('dialog',{name:'Modify order',exact:true});await expect(editor).toBeVisible();await expect(editor.locator('..')).toHaveAttribute('data-edition-blocked','true');await editor.getByRole('spinbutton',{name:/Quantity/}).fill('4');await expect(editor.getByRole('button',{name:'Modify',exact:true})).toBeDisabled();
 await expect(editor.locator('..')).toHaveAttribute('data-edition','studio');await editor.locator('..').click({position:{x:2,y:2}});await expect(editor).toBeVisible();await expect(editor.getByRole('spinbutton',{name:/Quantity/})).toHaveValue('4');await test.info().attach('editor-geometry',{body:JSON.stringify(await editor.evaluate(el=>({viewport:innerWidth,radius:getComputedStyle(el).borderRadius,width:el.getBoundingClientRect().width,padding:getComputedStyle(el.parentElement!).padding}))),contentType:'application/json'});if(width===390){const bounds=await editor.boundingBox();expect(bounds!.width).toBe(390);await expect.poll(()=>editor.evaluate(el=>getComputedStyle(el).borderRadius)).toBe('24px 24px 0px 0px');}
 await editor.screenshot({path:`test-results/studio-interactions/order-editor-${mode}-${width}.png`,animations:'disabled'});await page.screenshot({path:`test-results/studio-interactions/order-editor-page-${mode}-${width}.png`,animations:'disabled'});await editor.getByRole('button',{name:'Cancel',exact:true}).click();await expect(editor).not.toBeVisible();await expect(row.locator('[data-col="qty"]')).toHaveText('2/5');expect(writes).toBe(0);
 await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:`test-results/studio-interactions/orders-${mode}-${width}.png`,animations:'disabled'});
});

for(const mode of ['new','classic'] as const)for(const width of [390,1440])test(`Studio holding availability and mobile sorting ${mode} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control','verified',false,mode);
 await page.route('**/api/v1/kite/holdings',route=>route.fulfill({json:[{tradingsymbol:'ALPHA',exchange:'NSE',quantity:20,average_price:1200},{tradingsymbol:'BETA',exchange:'NSE',quantity:10,average_price:840,last_price:0,pnl:0,day_change:0,day_change_percentage:0}]}));
 await page.goto('/kite?page=holdings&account=appearance');await expect(page.getByRole('region',{name:'UI version settings'})).toBeVisible();const picker=page.getByRole('region',{name:'UI version settings'});await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
 const alpha=page.locator('.su-holdings-row').filter({hasText:'ALPHA'}),beta=page.locator('.su-holdings-row').filter({hasText:'BETA'});await expect(alpha).toBeVisible();await expect(alpha.locator('[data-label="LTP"]')).toHaveText('—');await expect(alpha.locator('[data-label="Current value"]')).toHaveText('—');await expect(beta.locator('[data-label="LTP"]')).toHaveText('0.00');await expect(beta.locator('[data-label="Day change"] .portfolio-content')).toHaveText('0.00%');
 const sort=page.locator('.su-holdings-table').getByRole('button',{name:/^Qty/});if(width===390){await page.getByRole('button',{name:'Holdings actions',exact:true}).click();await page.getByRole('combobox',{name:'Sort holdings',exact:true}).selectOption('quantity');await page.keyboard.press('Escape');}else{await expect(sort).toBeVisible();await sort.click();}await expect(page.locator('.su-holdings-row').first()).toContainText('BETA');await expect(sort.locator('..')).toHaveAttribute('aria-sort','ascending');
 const search=page.getByRole('textbox',{name:'Search holdings'});await search.fill('ALPHA');await expect(page.locator('.su-holdings-row')).toHaveCount(1);await expect(alpha.locator('[data-label="P&L"]')).toHaveText('—');await expect(alpha.getByRole('button',{name:/Exit/})).toBeVisible();
 if(width===390){await expect.poll(()=>alpha.evaluate(el=>getComputedStyle(el).display)).toBe('grid');const box=await alpha.boundingBox();expect(box!.width).toBeLessThanOrEqual(width);}
 await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:`test-results/studio-interactions/holdings-${mode}-${width}.png`,animations:'disabled'});
});

test('Studio positions accessibility at phone width',async({page})=>{
 await page.setViewportSize({width:390,height:844});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');await page.goto('/kite?page=positions&account=appearance');
 const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');await expect(page.locator('.pos-row').first()).toBeVisible();
 const results=await new AxeBuilder({page}).include('.stellar-app').analyze();await test.info().attach('positions-accessibility',{body:JSON.stringify(results.violations,null,2),contentType:'application/json'});
 expect(results.violations.filter(v=>v.impact==='critical'||v.impact==='serious')).toEqual([]);
});

for(const mode of ['new','classic'] as const)for(const width of [390,1440])test(`Studio strategy source cards and retained chart inspector ${mode} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await page.clock.install({time:new Date('2026-12-18T05:30:00Z')});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control','verified',false,mode);
 const fixture=studioGammaFixture();let writes=0;
 await page.route('**/api/v1/config/gamma-move**',route=>{if(route.request().method()!=='GET'){writes++;return route.fulfill({status:403,json:{detail:'No strategy writes in UI validation'}});}const path=new URL(route.request().url()).pathname;return route.fulfill({json:path.endsWith('/snapshot')?fixture.snapshot:path.endsWith('/history')?{days:fixture.snapshot.history_days,signals:[fixture.signal],count:1,tier_counts:{entry:1,strong_watchlist:0,watchlist_e1:0}}:{config:fixture.config,defaults:fixture.config,strategy:fixture.strategy,vocabularies:{},client_effective:{top_n_oi:1,base_tf_min:5}}});});
 page.on('request',request=>{if(request.method()!=='GET'&&/\/kite\/(orders|gtt)/.test(request.url()))writes++;});
 await page.goto('/kite?account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await expect(page.locator('.stellar-app')).toHaveAttribute('data-edition','studio');await page.keyboard.press('Escape');
 const market=mode==='new'?page.locator('.st-history-plot'):page.locator('.kd-market-chart');await expect(market).toBeVisible();await market.evaluate(el=>el.setAttribute('data-strategy-history-owner','original'));
 const navigation=width===390?page.getByRole('navigation',{name:'Mobile navigation'}):page.getByRole('complementary',{name:'Workspace navigation'});await navigation.getByRole('button',{name:'Signals',exact:true}).click();await page.getByRole('tab',{name:/Gamma Unwind/}).click();
 await expect(market).toBeVisible();await expect(market).toHaveAttribute('data-strategy-history-owner','original');await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.screenshot({path:`test-results/studio-interactions/strategy-home-${mode}-${width}.png`,animations:'disabled'});
 const board=page.locator('.sterling-signal-board');await expect(board).toBeVisible();await expect(board).toContainText('RELIANCE');
 await board.locator('button[data-kite-action="chart"]').first().click();const inspector=page.locator('[data-studio-inspector="true"]');await expect(inspector).toBeVisible();await expect(board.getByRole('article').first()).toBeVisible();await expect(board.getByRole('article').first()).toContainText('RELIANCE26DEC3000CE');
 const chart=mode==='new'?page.locator('.st-primary-region'):page.locator('[data-workspace-pane="dashboard"]');await expect(chart).toBeVisible();await expect(chart.getByText('90 bars',{exact:false}).first()).toBeVisible();await expect(chart.getByText('Loading chart…',{exact:true})).toBeHidden();await expect(chart.locator('canvas').first()).toBeVisible();if(width===1440){const left=await board.boundingBox(),right=await chart.boundingBox();expect(left!.x+left!.width).toBeLessThanOrEqual(right!.x+1);}
 await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:`test-results/studio-interactions/strategy-${mode}-${width}.png`,animations:'disabled'});expect(writes).toBe(0);
 const canvas=chart.locator('canvas').first();await canvas.evaluate(el=>el.setAttribute('data-strategy-chart-owner','original'));
 for(const edition of ['Current','Studio']){await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));const settings=page.getByRole('region',{name:'UI version settings'});await expect(settings).toBeVisible();await settings.getByRole('radio',{name:new RegExp(edition)}).check();await settings.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');await expect(canvas).toHaveAttribute('data-strategy-chart-owner','original');}
 expect(writes).toBe(0);
 const reference=await page.context().newPage();await reference.setViewportSize({width,height:width===390?844:900});await reference.goto(new URL('./studio-reference/index.html',import.meta.url).href);await reference.evaluate("nav('Gamma-Unwind')");await expect(reference.locator('main h1').first()).toHaveText('Gamma-Unwind');await reference.screenshot({path:`test-results/studio-interactions/strategy-reference-${width}.png`,animations:'disabled'});await reference.close();
});

test('Studio chart supports keyboard inspection without changing its period',async({page})=>{
 await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');await page.goto('/kite?account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await expect(page.locator('.stellar-app')).toHaveAttribute('data-edition','studio');await page.keyboard.press('Escape');
 const chart=page.locator('.st-history-plot');const summary=page.locator('.st-chart-summary strong');await expect(chart).toBeVisible();const latest=await summary.textContent();await chart.focus();await page.keyboard.press('Home');await expect(summary).not.toHaveText(latest!);await expect(chart.getByRole('status')).not.toBeEmpty();await expect(page.getByLabel('Chart period')).toHaveValue('3m');await page.keyboard.press('End');await expect(summary).toHaveText(latest!);await page.keyboard.press('Escape');await expect(chart.getByRole('status')).toBeEmpty();
});

test('edition Undo remains available after closing Appearance and retains the chart owner',async({page})=>{
 await page.setViewportSize({width:390,height:844});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');await page.goto('/kite');
 const chart=page.locator('.st-history-plot');await expect(chart).toBeVisible();await chart.evaluate(el=>el.setAttribute('data-undo-owner','original'));
 const appearance=await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'));
 await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));
 const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
 const toast=page.getByRole('region',{name:'UI version updated'});await expect(toast).toBeVisible();await toast.getByRole('button',{name:'Undo',exact:true}).focus();const bounds=await toast.boundingBox();expect(bounds!.x).toBeGreaterThanOrEqual(0);expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(390);expect(bounds!.y+bounds!.height).toBeLessThanOrEqual(756);
 await page.screenshot({path:'test-results/studio-interactions/edition-undo-390.png',animations:'disabled'});
 await toast.getByRole('button',{name:'Undo',exact:true}).click();await expect(page.locator('.stellar-app')).not.toHaveAttribute('data-edition','studio');await expect(toast).not.toBeVisible();await expect(chart).toHaveAttribute('data-undo-owner','original');expect(await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'))).toBe(appearance);
});

for(const mode of ['new','classic'] as const)for(const width of [390,1440])test(`Studio settings retains native sections and excludes archives ${mode} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control','verified',false,mode);let writes=0;
 page.on('request',request=>{if(request.method()!=='GET'&&/\/api\/v1\/(config|kite\/accounts)/.test(request.url()))writes++;});
 await page.goto('/kite?page=connect&account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
 await expect(page.getByRole('region',{name:'UI version updated'})).not.toBeVisible({timeout:10000});
 const settings=page.locator('.kite-settings-hub');await expect(settings).toBeVisible();const sections=settings.getByRole('navigation',{name:'Kite settings sections'});await expect(sections.getByRole('button',{name:/Archived|Vector/i})).toHaveCount(0);await expect(settings.locator('select[aria-label="Settings section"]')).not.toContainText(/Archived|Vector/i);if(width===390)await expect(settings.getByRole('combobox',{name:'Settings section',exact:true})).toBeVisible();else await expect(sections).toBeVisible();
 await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);await page.screenshot({path:`test-results/studio-interactions/settings-${mode}-${width}.png`,animations:'disabled'});expect(writes).toBe(0);
 const reference=await page.context().newPage();await reference.setViewportSize({width,height:width===390?844:900});await reference.goto(new URL('./studio-reference/index.html',import.meta.url).href);await reference.evaluate("nav('Settings')");await expect(reference.locator('main h1').first()).toHaveText('Settings');await reference.screenshot({path:`test-results/studio-interactions/settings-reference-${width}.png`,animations:'disabled'});await reference.close();
});


test('Echo native artwork quick actions retain selection and the protected engine across editions',async({page})=>{
 await page.setViewportSize({width:390,height:844});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');await page.route('https://**',route=>route.abort());
 await page.route('**/api/v1/media/radio/document**',async route=>route.fulfill({contentType:'text/html',body:await readFile(new URL('../../backend/app/media_templates/radio.html',import.meta.url),'utf8')}));
 await page.goto('/radio?account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await expect(page.locator('.stellar-app')).toHaveAttribute('data-edition','studio');await picker.getByLabel('Studio palette').selectOption('dark');await page.keyboard.press('Escape');
 const frame=page.frameLocator('[data-testid="sterling-radio-frame"]');await expect(frame.locator('body')).toHaveAttribute('data-edition','studio');await page.getByRole('button',{name:'Explore radio map',exact:true}).click();await expect(frame.locator('#radio-explore')).toBeVisible();await page.getByRole('navigation',{name:'Mobile navigation'}).getByRole('button',{name:'Listen now',exact:true}).click();await expect(frame.getByRole('dialog',{name:'Now Playing',exact:true})).not.toBeVisible();const quick=frame.locator('.su-echo-quick-card').first();await expect(quick).toBeVisible();const selected=await quick.locator('strong').textContent();
 const engine=frame.locator('#audio-engine');await engine.evaluate(el=>el.setAttribute('data-native-quick-owner','original'));await quick.click();await expect(frame.locator('#sp-mini-title')).toHaveText(selected!);await expect(engine).toHaveAttribute('data-native-quick-owner','original');
 await page.screenshot({path:'test-results/studio-interactions/echo-quick-selected-390.png',animations:'disabled'});
 await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));const settings=page.getByRole('region',{name:'UI version settings'});await expect(settings).toBeVisible();await settings.getByRole('radio',{name:/Current/}).check();await settings.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');await expect(frame.locator('body')).not.toHaveAttribute('data-edition','studio');await expect(frame.locator('#sp-top-compact-grid .su-echo-quick-card')).toHaveCount(0);await expect(frame.locator('#sp-top-compact-grid>[data-radio-click]')).not.toHaveCount(0);await expect(engine).toHaveAttribute('data-native-quick-owner','original');await expect(frame.locator('#sp-mini-title')).toHaveText(selected!);
});
