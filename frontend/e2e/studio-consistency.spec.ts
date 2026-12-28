import {mkdir,writeFile} from 'node:fs/promises';
import {test,expect} from '@playwright/test';
import {mockStellarApp} from './fixtures/stellarFixture';
import {serveStellarBuild} from './fixtures/serveStellarBuild';

// Traverse actual modules in one mounted workspace; only existing read fixtures are served.
for(const width of [390,1440])for(const tone of ['light','dark'] as const)test(`Studio shared styles and active module traversal ${tone} ${width}`,async({page})=>{
 test.setTimeout(180000);
 await page.setViewportSize({width,height:width===390?844:900});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');
 await page.goto('/kite?account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();
 await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await picker.getByLabel('Studio palette').selectOption(tone);await page.keyboard.press('Escape');
 await expect(page.locator('.stellar-app')).toHaveAttribute('data-tone',tone);
 const report=[];await mkdir('test-results/studio-consistency',{recursive:true});
 for(const id of ['dashboard','positions','orders','holdings','pcr','astro','backtest','more','data','todo','changelog','connect','help']){
  await page.evaluate(id=>{dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'overview'}));dispatchEvent(new CustomEvent('kite-nav-click',{detail:id}));},id);
  await expect(page.locator('.stellar-app main:visible').first()).toBeVisible();
  await page.waitForTimeout(180);
  await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);
  const state=await page.locator('.stellar-app main:visible').first().evaluate(el=>{
   const visible=(n:Element)=>!!n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden';
   const style=getComputedStyle(el),root=el.closest('.stellar-app')!;
   return {title:[...el.querySelectorAll('h1')].filter(visible).map(n=>n.textContent),font:style.fontFamily,canvas:style.getPropertyValue('--su-canvas').trim(),paper:style.getPropertyValue('--su-paper').trim(),overflow:root.scrollWidth-root.clientWidth,
    controls:[...el.querySelectorAll<HTMLButtonElement>('.st-button,.st-icon-button,.sdl-btn,.control-page-header .kw-pane-control')].filter(visible).map(n=>{const s=getComputedStyle(n),r=n.getBoundingClientRect();return {name:n.getAttribute('aria-label')||n.textContent?.trim(),height:r.height,radius:s.borderRadius,font:s.fontFamily,size:s.fontSize,disabled:n.disabled};})};
  });report.push({id,...state});
  await page.screenshot({path:`test-results/studio-consistency/${id}-${tone}-${width}.png`,animations:'disabled'});
 }
 await writeFile(`test-results/studio-consistency/audit-${tone}-${width}.json`,JSON.stringify(report,null,2));
 await test.info().attach('shared-style-audit',{body:JSON.stringify(report,null,2),contentType:'application/json'});
 for(const row of report){expect.soft(row.title.length,`${row.id} visible page title`).toBeGreaterThan(0);expect.soft(row.overflow,`${row.id} root overflow`).toBeLessThanOrEqual(1);for(const c of row.controls){expect.soft(c.height,`${row.id} ${c.name} touch height`).toBeGreaterThanOrEqual(44);}}
});

for(const tone of ['light','dark'] as const)test(`Studio phone keeps the ledger visible and secondary actions reachable ${tone}`,async({page})=>{
 await page.setViewportSize({width:390,height:844});await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');
 await page.goto('/kite?page=positions&account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();
 await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await picker.getByLabel('Studio palette').selectOption(tone);await page.keyboard.press('Escape');
 await expect(page.getByRole('region',{name:'UI version updated'})).not.toBeVisible({timeout:10000});
 await expect(page.getByRole('button',{name:/^Notifications/})).not.toBeVisible();
 const summary=await page.getByRole('definition').count();
 const strip=await page.locator('.st-summary-strip').boundingBox();expect(strip!.height).toBeLessThanOrEqual(220);
 const row=page.locator('.pos-row').first();await expect(row).toBeVisible();const box=await row.boundingBox();expect(box!.y).toBeLessThan(560);
 const geometry=await page.locator('main.st-kite').evaluate(el=>{
  const rect=(selector:string)=>{const b=el.querySelector(selector)!.getBoundingClientRect();return {x:b.x,y:b.y,width:b.width,height:b.height,right:b.right};};
  return {contentLeft:el.getBoundingClientRect().x+parseFloat(getComputedStyle(el).paddingLeft),metrics:[...el.querySelectorAll('.st-summary-strip dd')].map(n=>n.getBoundingClientRect().y),strip:rect('.st-summary-strip'),search:rect('[name="position-search"]'),row:rect('.pos-row'),pnl:rect('.pos-row [data-col="pnl"]'),qty:rect('.pos-row [data-col="qty"]')};
 });
 expect(Math.abs(geometry.metrics[0]-geometry.metrics[1])).toBeLessThanOrEqual(1);
 expect(geometry.metrics[2]).toBeGreaterThan(geometry.metrics[1]);
 for(const r of [geometry.strip,geometry.search,geometry.row])expect(Math.abs(r.x-geometry.contentLeft)).toBeLessThanOrEqual(1);
 expect(geometry.row.height).toBeLessThan(160);expect(Math.abs(geometry.pnl.right-geometry.qty.right)).toBeLessThanOrEqual(1);

 await page.screenshot({path:`test-results/studio-consistency/positions-minimal-${tone}-390.png`,animations:'disabled'});
 await page.getByRole('button',{name:'Page options',exact:true}).click();await expect(page.getByRole('button',{name:/^Notifications/})).toBeVisible();await expect(page.getByLabel('Account book')).toBeVisible();
 await page.keyboard.press('Escape');await expect(page.getByRole('button',{name:'Page options',exact:true})).toBeFocused();await expect(page.getByRole('button',{name:/^Notifications/})).not.toBeVisible();
 await page.getByRole('button',{name:'Position ledger actions',exact:true}).click();await expect(page.getByRole('button',{name:'Download',exact:true})).toBeVisible();await page.keyboard.press('Escape');
 await test.info().attach('mobile-density',{body:JSON.stringify({summaryDefinitions:summary,summaryHeight:strip!.height,firstRowY:box!.y}),contentType:'application/json'});
});
