import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
for(const theme of ['sterling-control','sterling-control-dark'])for(const width of [320,360,390,480,1440])test(`signal-first workspace ${theme} ${width}`,async({page},testInfo)=>{
 const until=Date.now(),writes:string[]=[];
 await page.route('**/api/**',async route=>{
  const request=route.request(),url=new URL(request.url());if(request.method()!=='GET')writes.push(request.method());
  if(url.pathname.endsWith('/signal-status'))return route.fulfill({json:{account_id:'fixture',market:'closed',connected:true,scanner_configured:false,live_entry_authorized:false}});
  if(url.pathname.endsWith('/opportunities/history'))return route.fulfill({json:{account_id:'fixture',rows:[],truncated:false,coverage:'saved_historical_results_only',qualified_count:0,
   connected_strategies:['Intraday','Scalp','BTST','Expiry','Dual'],market_wide:false,history_days:15,from_ms:until-15*86400000,until_ms:until,as_of_ms:until,archive_count:0,candidate_count:0,wait_count:0,history_policy:'observed_signal_time_else_explicit_saved_time_no_backfill',
   strategy:url.searchParams.get('strategy')??'All',matching_count:0,next_cursor:null}});
  if(url.pathname.endsWith('/automatic-scan'))return route.fulfill({json:{account_id:'fixture',job:null}});
  if(url.pathname.endsWith('/status'))return route.fulfill({json:{account_id:'fixture',connected:true}});
  return route.fulfill({json:{}});
 });
 await page.setViewportSize({width,height:900});await page.goto('/e2e/options-research/history.html');
 await page.evaluate(theme=>document.documentElement.dataset.appearance=theme,theme);
 await expect(page.getByText('No recorded signals match this date range and filters.')).toBeVisible();
 await expect(page.getByRole('combobox',{name:'PCR version'})).toHaveValue('extended');
 await expect(page.getByRole('navigation',{name:'PCR signal horizons'}).getByRole('button')).toHaveText(['All','Scalp','Intraday','BTST','Expiry','Dual']);
 await expect(page.getByText(/six-principle options strategy/)).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Scan all eligible'})).not.toBeVisible();
 await expect(page.getByRole('button',{name:'Comfy view'})).not.toBeVisible();
 await expect(page.getByRole('button',{name:'All instruments'})).not.toBeVisible();
 await expect(page.getByText('Earlier in this scan',{exact:true})).toHaveCount(0);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:testInfo.outputPath('workspace.png'),fullPage:true});
 const scan=await new AxeBuilder({page}).include('main').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();expect(scan.violations).toEqual([]);
 await page.getByText('Scan controls',{exact:true}).click();await expect(page.getByRole('button',{name:'Scan all eligible'})).toBeDisabled();
 await expect(page.getByText('History filters and details',{exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'Analysis',exact:true}).click();
 await expect(page.getByRole('region',{name:'Extended PCR analysis'})).toBeVisible();
 for(const label of ['All F&O','All F&O underlyings','Futures Flow','Options Intelligence','Opportunity radar'])await expect(page.getByText(label,{exact:true})).toHaveCount(0);
 await expect(page.getByRole('navigation',{name:'PCR workspace views'}).getByRole('button')).toHaveText(['Positioning','Data coverage','Replay / Studies']);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:testInfo.outputPath('analysis.png'),fullPage:true});
 await page.getByRole('button',{name:'Replay / Studies'}).click();await page.getByRole('button',{name:'Frozen research studies'}).click();
 await expect(page.getByLabel('Require registration before the test period')).toBeVisible();
 expect(writes).toEqual([]);
});
