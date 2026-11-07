import type {Page} from '@playwright/test';
import {mockGuidelinesApp, type GuidelineTheme} from './guidelinesApp';

export type StellarScenario = 'verified' | 'offline' | 'empty' | 'partial' | 'failed';
// Synthetic validation records only. Production components never import this file.
export function stellarFixtureData(path: string, scenario: StellarScenario = 'verified'): {status?:number; json:unknown} | null {
  const connected = scenario !== 'offline';
  const holdings = scenario === 'empty' ? [] : [
    {tradingsymbol:'ALPHA',exchange:'NSE',quantity:20,average_price:1200,...(scenario === 'partial' ? {} : {last_price:1248})},
    {tradingsymbol:'BETA',exchange:'NSE',quantity:10,average_price:840,last_price:812},
  ];
  if (path === '/api/v1/kite/status') return {json:{connected,validated:true,user_name:'Stellar QA',message:'Isolated browser fixture'}};
  if (path === '/api/v1/kite/holdings') return scenario === 'failed' ? {status:503,json:{detail:'Fixture holdings unavailable'}} : {json:holdings};
  if (path === '/api/v1/kite/positions') return {json:{net:scenario === 'empty' ? [] : [{tradingsymbol:'ALPHA',exchange:'NSE',quantity:5,pnl:240,product:'MIS',last_price:1248,average_price:1200},{tradingsymbol:'CLOSED',exchange:'NSE',quantity:0,pnl:9999}],day:[]}};
  if (path === '/api/v1/kite/margins') return {json:{equity:{net:275640,utilised:{debits:24360},available:{opening_balance:300000}},commodity:{net:50000,utilised:{debits:0},available:{opening_balance:50000}}}};
  if (path === '/api/v1/kite/quote') return {json:{'NSE:NIFTY 50':{last_price:24356.75,ohlc:{close:24222.5}},'NSE:NIFTY BANK':{last_price:51962.1,ohlc:{close:52190}},'NSE:ALPHA':{last_price:1248,ohlc:{close:1220},depth:{buy:[{price:1247.9,quantity:75}],sell:[{price:1248.1,quantity:50}]}},'NSE:BETA':{last_price:812,ohlc:{close:830}}}};
  if (path.startsWith('/api/v1/candles/')) return {json:Array.from({length:90},(_,i) => {const close=23100+i*14+Math.sin(i*.35)*180;return {time:Date.UTC(2026,7,9+i)/1000,open:close-22,high:close+55,low:close-65,close,volume:250000+i*500};})};
  if (path === '/api/v1/kite/ipos' || path === '/api/v1/kite/corporate-actions') return {json:[]};
  if (path === '/api/v1/kite/engine/config') return {json:{engine_enabled:false,auto_scan:false,default_engine:'supertrend',trading_mode:'SHADOW',scan_indices:[],scan_stocks:[]}};
  if (path === '/api/v1/kite/engine/signals') return {json:{rows:[],scanning:false,auto_scan:false,scan_count:0}};
  if (path === '/api/v1/kite/engine/activity') return {json:{events:[],logs:[],market_open:false,scanning:false,auto_scan:false}};
  if (path === '/api/v1/kite/engine/open-positions') return {json:{positions:[]}};
  if (path === '/api/v1/kite/engine/server-logs') return {json:{logs:[]}};
  if (path === '/api/v1/kite/engine/readiness') return {json:{ready:false,blockers:['Isolated validation; live execution blocked']}};
  if (path === '/api/v1/kite/ticker/status') return {json:{connected:false,active:false,subscribed:[],tick_count:0}};
  if (path === '/api/v1/kite/orders' || path === '/api/v1/kite/trades' || path === '/api/v1/kite/gtt') return {json:[]};
  if (path === '/api/v1/ops/live-status') return {json:{safe_mode:{state:'ON',active:true,reason:'Isolated validation',triggers:['OPERATOR']},live_execution:{enabled:false,kill_switch:true},recovery:{overall:'clear'},exposure:{observed:true,fresh:true,age_seconds:2}}};
  if (path === '/api/v1/sim/status') return {status:403,json:{detail:'Simulation not granted in this fixture'}};
  if (path === '/api/v1/alerts' || path === '/api/v1/ops/alerts') return {json:{alerts:[],unacknowledged:0,critical_unacknowledged:0}};
  return null;
}
export async function mockStellarApp(page: Page, theme: GuidelineTheme = 'stellar', scenario: StellarScenario = 'verified', admin = false) {
  await mockGuidelinesApp(page,theme,admin,false,true,{'sterling_auto_fit_density':'false'});
  await page.route('**/api/v1/**',async route => {
    if (!['GET','HEAD','OPTIONS'].includes(route.request().method())) return route.fallback();
    const result = stellarFixtureData(new URL(route.request().url()).pathname,scenario);
    return result ? route.fulfill(result) : route.fallback();
  });
}
