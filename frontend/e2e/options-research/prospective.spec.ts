import {expect,test} from '@playwright/test';
for(const width of [320,1440])test(`prospective registration follows IST and retains unknown outcomes ${width}`,async({page})=>{
 const start=Date.parse('2026-11-22T18:30:00Z'),id='a'.repeat(64);let saved:any;const writes:string[]=[];
 await page.clock.install({time:new Date(start-10000)});await page.clock.pauseAt(new Date(start-1));
 await page.route('**/api/**',async route=>{
  writes.push(route.request().method());const body=route.request().postDataJSON();
  if(!route.request().url().endsWith('/run')){
   const {account_id,...plan}=body;saved={id,account_id,qualified:false,state:'registered',created_ms:start-1,completed_ms:null,
    manifest:{qualified:false,plan,implementation:{version:'pcr-frozen-continuation-study-v1',calendar_policy:'fixture',module_sha256:{fixture:'b'.repeat(64)}}},result:null};
   return route.fulfill({json:saved});
  }
  const arm={candidates:0,completed:0,incomplete:0,wins:0,losses:0,breakeven:0,observed_net_pnl:null,observed_mean_pnl:null,observed_win_rate:null,observed_profit_factor:null,all_candidate_net_pnl:null};
  const batch={version:'pcr-continuation-batch-v1',qualified:false,captures:0,unused_tail_captures:0,context_rejected:0,no_candidate:0,baseline:arm,challenger:arm,windows:[],sessions:[],matched_observed_delta:null,matched_completed_windows:0,complete_comparison:false};
  const fold=(name:string)=>({from_date:saved.manifest.plan[name+'_from'],to_date:saved.manifest.plan[name+'_to'],snapshot_ids:[],result:batch});
  return route.fulfill({json:{...saved,state:'completed',completed_ms:start+86400000,result:{version:'pcr-frozen-continuation-study-v1',qualified:false,
   folds:{train:fold('train'),validation:fold('validation'),test:fold('test')},capture_count:0,embargo_snapshot_ids:[],observations:[],limitations:['Fixture only'],
   prospective_registration:{version:'pcr-prospective-registration-v1',required:true,registered_ms:start-1,test_start_ms:start,test_observations:0,receipt_checked_observations:0,status:'no_test_observations',independent_unseen_test_verified:false,performance_verified:false},
   receipt_causality_verified:false,walk_forward_verified:false,unseen_test_verified:false,performance_verified:false}}});
 });
 await page.setViewportSize({width,height:1000});await page.goto('/e2e/options-research/b0.html');
 for(const [label,value] of Object.entries({'train from':'2026-11-17','train to':'2026-11-17','validation from':'2026-11-19','validation to':'2026-11-19','test from':'2026-11-23','test to':'2026-11-23','Study expiry':'2026-11-26','Embargo days':'1','Captures per window':'5','Minimum spot move (bps)':'10','Minimum OI imbalance (0–1)':'.2','Lots per leg':'1','Additional round-trip cost (₹)':'10','Net target (₹)':'50','Net stop loss (₹)':'50','Maximum observation gap (ms)':'60000','Minimum entry delay (ms)':'1000','Maximum entry delay (ms)':'30000'}))await page.getByLabel(label,{exact:true}).fill(value);
 await page.getByLabel('Require registration before the test period').check();
 const register=page.getByRole('button',{name:'Register frozen study'});await expect(register).toBeEnabled();
 await page.clock.setSystemTime(start);await page.getByLabel('Net target (₹)',{exact:true}).fill('51');await expect(register).toBeDisabled();
 await page.clock.setSystemTime(start-1);await page.getByLabel('Net target (₹)',{exact:true}).fill('50');await register.click();
 await expect(page.getByText('Registered — not evaluated')).toBeVisible();expect(saved.manifest.plan.require_prospective_test).toBe(true);
 await page.clock.setSystemTime(start+86400000);await page.getByRole('button',{name:'Evaluate frozen study'}).click();
 await expect(page.getByText(/Prospective registration: No test observations recorded/)).toBeVisible();
 await expect(page.getByText('Completed — unqualified research')).toBeVisible();
 expect(writes).toEqual(['POST','POST']);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
});
