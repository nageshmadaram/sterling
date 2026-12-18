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
  await expect(page.locator('.stellar-app')).toHaveAttribute('data-edition','studio');await page.keyboard.press('Escape');await expect(page.locator('.three')).toBeVisible();
 },{workspace:'ARC',width,height:width===768?1024:width===390?844:900});
});
