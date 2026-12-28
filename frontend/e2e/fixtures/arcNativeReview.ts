import {readFile} from 'node:fs/promises';
import {expect,type Page} from '@playwright/test';
import {mockStellarApp} from './stellarFixture';
import {serveStellarBuild} from './serveStellarBuild';
import {studioGammaFixture} from './studioStrategy';
import {emaConfig,emaSnapshot} from '../../src/test/emaTrendFixtures';
export async function openStudio(page:Page,tone:string,variant:'ready'|'loading'|'denied'|'failed'='ready',layout:'classic'|'new'='new',setup?:()=>Promise<void>){
 await serveStellarBuild(page);await mockStellarApp(page,'sterling-control','verified',true,layout);
 await page.route('**/api/v1/kite/engine/config',r=>r.request().method()==='GET'?r.fulfill({json:{engine_enabled:false,auto_scan:false,auto_execute:false,default_engine:'supertrend',horizon_mode:'intraday',trail_target:'fast',exit_mode:'one_red',scan_source:'spot',strike_moneyness:['ATM'],scan_indices:[],scan_stocks:[],scan_all_stocks:false,scan_stock_contracts:true,scan_expiries:['weekly','monthly'],deriv_expiries:['monthly'],enabled_vehicles:['otm_options'],vehicle:'otm_options',stop_mode:'both',max_lots:1,risk_pct:1,risk_sizing:true,scan_expiries_indices:null,scan_expiries_stocks:null}}):r.fulfill({status:403,json:{detail:'Writes blocked in browser review'}}));
 await page.route('**/api/v1/kite/status',r=>r.fulfill({json:{connected:true,validated:true,account_id:'arc-review',user_name:'ARC review'}}));
 await page.route('**/api/v1/kite/research-workspace/pcr/signal-status?*',r=>r.fulfill({json:{account_id:'arc-review',market:'closed',connected:true,scanner_configured:false,live_entry_authorized:false}}));
 await page.route('**/api/v1/kite/research-workspace/pcr/automatic-scan?*',r=>r.fulfill({json:{account_id:'arc-review',job:null}}));
 const snapback=JSON.parse(await readFile(new URL('./arc-snapback-config.json',import.meta.url),'utf8'));
 const stepup=JSON.parse(await readFile(new URL('./arc-stepup-signals.json',import.meta.url),'utf8'));
 await page.route('**/api/v1/config/snapback',r=>r.fulfill({json:snapback}));
 await page.route('**/api/v1/ema-trend/config',r=>r.fulfill({json:emaConfig()}));
 await page.route('**/api/v1/ema-trend/snapshot**',r=>r.fulfill({json:emaSnapshot()}));
 await page.route('**/api/v1/stepup/signals**',r=>r.fulfill({json:stepup}));
 await page.route('**/api/v1/stepup/universe?*',r=>r.fulfill({json:{config:{mode:'auto',segments:['NSE','NFO'],include:[],exclude:[]},revision:'review-1',selected_count:0,catalog_count:0,option_eligible_count:0,match_count:0,coverage:{},items:[],unavailable_saved_keys:[]}}));
 const gammaRead=studioGammaFixture();
 await page.route('**/api/v1/config/gamma-move/snapshot**',r=>r.fulfill({json:gammaRead.snapshot}));
 await page.route('**/api/v1/config/gamma-move/history**',r=>r.fulfill({json:{days:gammaRead.snapshot.history_days,signals:[gammaRead.signal],count:1,tier_counts:{entry:1,strong_watchlist:0,watchlist_e1:0}}}));
 const gamma=JSON.parse(await readFile(new URL('../../src/components/__tests__/fixtures/gamma-move.json',import.meta.url),'utf8'));
 await page.route('**/api/v1/config/gamma-move',r=>r.request().method()==='GET'?r.fulfill({json:gamma}):r.fulfill({status:403,json:{detail:'Writes blocked in browser review'}}));
 let release=()=>{};
 if(variant!=='ready'){
  const gate=new Promise<void>(resolve=>release=resolve);
  await page.route('**/api/v1/config/gamma-move',async route=>{
   if(variant==='loading'){await gate;return route.fulfill({json:gamma}).catch(()=>{});}
   return route.fulfill({status:variant==='denied'?403:503,json:{detail:'Isolated read-state review'}});
  });
 }
 await setup?.();
 await page.goto('/kite?account=appearance');const picker=page.getByRole('region',{name:'UI version settings'});await expect(picker).toBeVisible();await picker.getByRole('radio',{name:/Studio/}).check();await picker.getByRole('button',{name:'Apply version'}).click();await picker.getByLabel('Studio palette').selectOption(tone);await page.keyboard.press('Escape');
 await expect(page.locator(layout==='classic'?'.sterling-workspace-shell':'.stellar-app')).toHaveAttribute('data-tone',tone);await expect(page.getByRole('region',{name:'UI version updated'})).not.toBeVisible({timeout:10000});
 return {release};
}
export async function nav(page:Page,id:string){await page.evaluate(id=>{dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'overview'}));dispatchEvent(new CustomEvent('kite-nav-click',{detail:id}));},id);}
// Same OI values as OIView.test.tsx, adapted to the isolated ALPHA account and review date.
// Browser-only contract records; never imported by production code.
export function optionChainReview(){
 const expiry='2026-12-24';const leg=(oi:number,side:string,strike:number)=>({oi,ltp:1,iv:1,delta:0,theta:0,vega:0,gamma:0,symbol:`ALPHA26DEC${strike}${side}`});
 return {underlying:'ALPHA',spot:1248,atm_strike:1250,strike_step:50,expiries:[{date:expiry,dte:1,label:'24 Dec'}],chain:{[expiry]:[{strike:1200,isAtm:false,call:leg(12,'CE',1200),put:leg(20,'PE',1200)},{strike:1250,isAtm:true,call:leg(30,'CE',1250),put:leg(5,'PE',1250)}]}};
}
