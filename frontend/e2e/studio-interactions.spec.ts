import {test,expect} from '@playwright/test';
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
 await page.getByRole('button',{name:/^Notifications/}).click();
 const sheet=page.getByRole('dialog',{name:'Notification centre'});await expect(sheet).toBeVisible();
 await expect(sheet.locator('..')).toHaveAttribute('data-edition','studio');
 await expect.poll(async()=>{const box=await sheet.boundingBox();return box!.x+box!.width;}).toBeLessThanOrEqual(width+1);
 const box=await sheet.boundingBox();expect(box!.x).toBeGreaterThanOrEqual(0);
 await page.keyboard.press('Tab');expect(await sheet.evaluate(el=>el.contains(document.activeElement))).toBe(true);
 await sheet.screenshot({path:`test-results/studio-interactions/notifications-${width}.png`,animations:'disabled'});
 await page.keyboard.press('Escape');await expect(sheet).not.toBeVisible();await expect(page.getByRole('button',{name:/^Notifications/})).toBeFocused();
});
