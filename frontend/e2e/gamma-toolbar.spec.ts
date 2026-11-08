import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {test,expect} from '@playwright/test';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';
test.beforeEach(async({page,baseURL})=>{if(baseURL&&new URL(baseURL).hostname==='stellar.test')await serveStellarBuild(page);});

for(const theme of ['stellar','stellar-dark'] as const)for(const width of [390,1440]){
 test(`${theme} Gamma filters align at ${width}`,async({page},info)=>{
  await page.setViewportSize({width,height:1000});await mockGuidelinesApp(page,theme);
  const day=new Date().toISOString().slice(0,10);
  await page.route('**/api/v1/config/gamma-move/snapshot*',r=>r.fulfill({json:{day,today:day,
   historical:false,recorded:true,source:'live',coverage:[],replay_available:false,is_trading_day:true,
   latest_trading_day:day,history_days:[],strategy:{id:'gamma_move',name:'Gamma Unwind',enabled:true},
   config:{enabled:true,stop_mode:'both',execution_lots:1},scan:{},candidates:[],positions:[],
   warnings:[],blockers:[],mode:{is_paper:true}}}));
  await page.goto('/kite');
  await page.getByRole('group',{name:'Workspace view'}).getByRole('button',{name:'Signals',exact:true}).click();
  await page.getByRole('tab',{name:/Gamma Unwind/i}).click();
  const history=page.getByRole('button',{name:'Gamma history and coverage'});
  await expect(history).toBeInViewport();
  const toolbar=page.locator('.strategy-inline-controls');
  // A second padded footer used to inflate this row to ~50px and could wrap it.
  expect((await toolbar.boundingBox())!.height).toBeLessThanOrEqual(44);
  const box=await history.evaluate(el=>{const s=getComputedStyle(el);const p=getComputedStyle(el.parentElement!);return {color:s.color,parent:p.color,padding:p.paddingTop,wrap:p.flexWrap};});
  expect(box.color).toBe(box.parent);expect(box.padding).toBe('0px');expect(box.wrap).toBe('nowrap');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:info.outputPath('gamma-toolbar-'+width+'.png')});
  await history.click();await expect(page.getByRole('dialog',{name:'Gamma history and coverage'})).toBeVisible();
  await page.getByRole('button',{name:'Close strategy options'}).click();
  await expect(history).toBeInViewport();
 });
}
