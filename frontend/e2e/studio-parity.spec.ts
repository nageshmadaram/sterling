import {test,expect} from '@playwright/test';
import {mockStellarApp} from './fixtures/stellarFixture';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
// @ts-ignore supplied JavaScript helper
import {compareStudio} from './studio-reference/compare.mjs';
for(const width of [390,768,1440])test(`ARC reference comparison ${width}`,async({page})=>{
 await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');
 await compareStudio(page,async()=>{
  await page.goto('/kite?account=appearance');
  const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();
  await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();
  await expect(page.locator('.stellar-app')).toHaveAttribute('data-edition','studio');await page.keyboard.press('Escape');await expect(page.locator('.three')).toBeVisible();await expect(page.getByRole('region',{name:'UI version updated'})).not.toBeVisible({timeout:10000});
 },{workspace:'ARC',width,height:width===768?1024:width===390?844:900});
});
test('edition round trip retains chart owner and Current settings',async({page})=>{
 await serveStellarBuild(page);await mockStellarApp(page,'sterling-control');await page.goto('/kite');
 const chart=page.locator('.st-history-plot');await expect(chart).toBeVisible();await chart.evaluate(el=>el.setAttribute('data-continuity','original'));
 const original=await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'));
 for(const edition of ['Studio','Current']){
  await page.evaluate(()=>dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}})));
  const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:new RegExp(edition)}).check();await picker.getByRole('button',{name:'Apply version'}).click();await page.keyboard.press('Escape');
  const pulse=page.getByRole('region',{name:'System and data status'});
  await expect(pulse).toBeVisible();await expect(pulse).toContainText(/Live routing off|Routing unverified|Live routing enabled/);
  await expect(pulse).toContainText(/Broker/);
  await expect(chart).toHaveAttribute('data-continuity','original');
 }
 expect(await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'))).toBe(original);
});
