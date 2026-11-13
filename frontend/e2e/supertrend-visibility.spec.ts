import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {test,expect} from '@playwright/test';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';
test.beforeEach(async({page,baseURL})=>{if(baseURL&&new URL(baseURL).hostname==='stellar.test')await serveStellarBuild(page);});

// Synthetic read-only evidence. No broker session, real account or order request.
const config={engine_enabled:true,horizon_mode:'swing',trail_target:'fast',exit_mode:'one_red',
 exit_aligned_trail:false,strike_moneyness:['ATM'],scan_source:'spot',scan_expiries:['weekly','monthly'],
 scan_expiries_indices:null,scan_expiries_stocks:null,scan_indices:['NIFTY 50'],scan_stocks:[],
 scan_all_stocks:false,auto_execute:false,risk_sizing:true,risk_pct:1,max_lots:1,
 expiry_square_off_days:1,time_stop_bars:0,stop_mode:'both',directional_mode:false,
 vehicle:'otm_options',enabled_vehicles:['otm_options'],itm_depth:'ITM10',target_delta:null,
 futures_expiry:'near',adx_min:null,atr_pct_min:null,block_entry_minutes_before_close:0,
 max_spread_pct:null,min_oi:null,max_daily_loss_pct:null,wire_risk_infra:false};
function evidence(){return {generated_ms:Date.now(),scanning:false,scanning_label:'',next_scan_ms:0,
 auto_scan:false,market_open:false,feed_mode:'live',rows:[{underlying:'NIFTY 50',token:256265,
 exchange:'NSE',horizon_mode:'swing',signal_timeframe_minutes:60,regime:'BULL',
 alignment:{fast:1,mid:1,slow:1},direction:'long',option_type:'CE',spot:24010,stop_loss:23900,
 entry_sl:23890,exit_state:'0/1 red',score:85,timestamp_ms:Date.now(),source:'spot',
 is_active:true,is_fresh:false,legs:[{moneyness:'ATM',option_type:'CE',option_symbol:'SYNTHETIC24000CE',
 strike:24000,expiry:'2099-12-31',lot_size:75,token:44001}]}]};}

for(const theme of ['stellar','stellar-dark'] as const)for(const width of [390,960,1440]){
 test(`${theme} SuperTrend rows stay in viewport at ${width}`,async({page},info)=>{
  await page.setViewportSize({width,height:1000});
  await mockGuidelinesApp(page,theme,false,false,true,{'kite_st_today_only':'false','kite_st_show_ended':'true'});
  await page.route('**/api/v1/kite/engine/config',r=>r.fulfill({json:config}));
  await page.route('**/api/v1/kite/engine/signals*',r=>r.fulfill({json:evidence()}));
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('/kite');
  await page.getByRole('group',{name:'Workspace view'}).getByRole('button',{name:'Signals',exact:true}).click();
  const board=page.locator('.sterling-signal-board');
  await expect(board).toBeVisible();
  // Visibility alone passes for rows clipped below the dock. Prove on-screen geometry.
  await expect(board.locator('.sb-row').first()).toBeInViewport();
  const settings=page.locator('div[data-signal-table-settings]');
  await expect(settings).not.toHaveClass(/\bst-drawer\b/);
  expect((await settings.boundingBox())!.height).toBe(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:info.outputPath('supertrend-'+width+'.png')});
  expect(errors).toEqual([]);
 });
}
