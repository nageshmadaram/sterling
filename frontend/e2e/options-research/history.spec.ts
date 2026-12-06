import {expect,test} from '@playwright/test';
for(const width of [320,1440])test(`seven-day history is visible on closed market at ${width}`,async({page})=>{
 const until=Date.now(),t=until-2*86400000;const writes:string[]=[];
 const request={account_id:'fixture',underlying:'NIFTY',exchange:'NFO',expiry:'2026-12-31',mode:'continuation',cost_rupees:10};
 const row={id:'a'.repeat(64),created_ms:t,strategy:'Intraday',subtype:'continuation',instrument_class:'unknown',
 underlying:'NIFTY',exchange:'NFO',expiry:'2026-12-31',status:'candidate',qualified:false,live:false,request,
 history_ms:t,history_time_basis:'signal_observation',later_snapshot_ids:[],
 result:{version:'pcr-continuation-lifecycle-v1',qualified:false,live_entry_authorized:false,receipt_causality_verified:false,
 performance_verified:false,setup_state:'RESEARCH_CANDIDATE',sampled_state:'incomplete',reason:'Fixture archive ended',events:[],
 actual_net_pnl:null,sampled_net_pnl:null,last_mark_net_pnl:null,mfe_rupees:null,mae_rupees:null,
 entry_ms:null,exit_ms:null,entry_debit:null,exit_credit:null,
 card:{underlying:'NIFTY',exchange:'NFO',expiry:'2026-12-31',strike:100,side:'call',symbol:'FIXTURECE',quantity:50,
 signal_ms:t,quote_ms:t,spot_at_signal:99,spot_at_last_observation:99,ltp:8,bid:8,ask:8.2,entry_reference:8.2,max_entry:12,
 entry_vwap:null,exit_vwap:null,cost_rupees:10,stop_reference:null,target_reference:null,trail_reference:null}}};
 await page.route('**/api/**',async route=>{
  const req=route.request(),url=new URL(req.url());if(req.method()!=='GET')writes.push(req.method());
  if(url.pathname.endsWith('/signal-status'))return route.fulfill({json:{account_id:'fixture',market:'closed',connected:true,scanner_configured:false,live_entry_authorized:false}});
  if(url.pathname.endsWith('/opportunities/history')){
   const strategy=url.searchParams.get('strategy')??'All',rows=['All','Intraday'].includes(strategy)?[row]:[];
   return route.fulfill({json:{account_id:'fixture',rows,truncated:false,coverage:'saved_historical_results_only',qualified_count:0,
    connected_strategies:['Intraday','Scalp','BTST','Expiry','Dual'],market_wide:false,history_days:7,from_ms:until-7*86400000,
    until_ms:until,strategy,matching_count:rows.length,next_cursor:null}});
  }
  if(url.pathname.endsWith('/automatic-scan'))return route.fulfill({json:{account_id:'fixture',job:null}});
  if(url.pathname.endsWith('/status'))return route.fulfill({json:{account_id:'fixture',connected:true}});
  return route.fulfill({json:{}});
 });
 await page.setViewportSize({width,height:1000});await page.goto('/e2e/options-research/history.html');
 await expect(page.getByText('Market closed. No fresh signals.')).toBeVisible();
 await expect(page.getByRole('heading',{name:'Historical signals · last 7 days'})).toBeVisible();
 await expect(page.getByText('NIFTY DEC 100 CE',{exact:true})).toBeVisible();
 await expect(page.getByText(/Signal observation:/)).toBeVisible();
 expect(writes).toEqual([]);
});
