import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {expect,test} from '@playwright/test';

test.beforeEach(async({page,baseURL})=>{if(baseURL&&new URL(baseURL).hostname==='stellar.test')await serveStellarBuild(page);});

for(const scenario of ['offline','empty','failed','partial','verified'] as const){
 test(`Dashboard data ${scenario}`,async({page},info)=>{
  let fail=scenario==='failed';
  const connected=scenario!=='offline';
  const holdings=scenario==='partial'?[{tradingsymbol:'TEST',exchange:'NSE',quantity:2,average_price:100}]
    :scenario==='verified'?[{tradingsymbol:'TEST',exchange:'NSE',quantity:2,average_price:100,last_price:120}]:[];
  const positions=scenario==='verified'?{net:[{tradingsymbol:'ZERO',exchange:'NSE',quantity:0,net_quantity:10,pnl:500},{tradingsymbol:'OPEN',exchange:'NSE',quantity:1,pnl:0}],day:[]}:{net:[],day:[]};
  let preferences:Record<string,string>={sterling_theme:'light',sterling_theme_default_migrated_v1:'true',sterling_appearance_v1:JSON.stringify({preset:'',base:'light',font:'preset',motion:'off',background:'plain',corners:'preset',accent:'',favorites:[]})};
  await page.addInitScript(values=>{
   if(window.top!==window)return;
   for(const [key,value]of Object.entries(values))localStorage.setItem(key,value);
   sessionStorage.setItem('sterling.auth.access','dashboard-data-fixture');
  },preferences);
  await page.route('**/api/v1/**',async route=>{
   const path=new URL(route.request().url()).pathname;
   if(path==='/api/v1/auth/preferences'&&route.request().method()==='PATCH')preferences={...preferences,...route.request().postDataJSON()?.values};
   if(path==='/api/v1/kite/holdings'&&fail)return route.fulfill({status:503,json:{detail:'Fixture unavailable'}});
   const data=path==='/api/v1/auth/me'?{user_id:'flow-audit',username:'auditor',role:'user',administrator:false,features:{kite:true,radio:true,tv:true},policy_revision:1}
    :path==='/api/v1/auth/profile'?{user_id:'flow-audit',username:'auditor',display_name:'Flow audit',photo:'',role:'user'}
    :path==='/api/v1/auth/preferences'?{initialized:true,values:preferences}
    :path==='/api/v1/settings/capabilities'?{user_id:'flow-audit',revision:1,administrator:false,active:true,sections:{}}
    :path==='/api/v1/kite/status'?{connected,user_name:'Fixture account'}
    :path==='/api/v1/kite/holdings'?holdings
    :path==='/api/v1/kite/positions'?positions
    :path==='/api/v1/kite/margins'?{equity:{net:0,utilised:{debits:0},available:{opening_balance:0}}}
    :path==='/api/v1/kite/quote'?{'NSE:TEST':{last_price:120,ohlc:{close:100}},'NSE:OPEN':{last_price:100,ohlc:{close:100}}}
    :path==='/api/v1/kite/ipos'||path==='/api/v1/kite/corporate-actions'?[]:null;
   return data!==null?route.fulfill({json:data}):route.fulfill({status:503,json:{detail:'No live services in this fixture'}});
  });
  await page.routeWebSocket('**/api/v1/stream/ws**',socket=>socket.onMessage(()=>{}));
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
  const dashboard=page.locator('.kite-dashboard-parity');
  await expect(dashboard).toBeVisible();
  if(scenario==='offline'){
   await expect(dashboard.getByText('Connect to view holdings',{exact:true})).toBeVisible();
   await expect(dashboard.getByText('No open positions',{exact:true})).toHaveCount(0);
   await expect(dashboard.getByText(/No holdings were returned/)).toHaveCount(0);
  }else if(scenario==='empty'){
   await expect(dashboard.getByText(/No holdings were returned/)).toBeVisible();
   await expect(dashboard.getByText('No open positions',{exact:true})).toBeVisible();
   await expect(dashboard.getByRole('region',{name:'Market calendar'}).getByText('No events returned')).toBeVisible();
  }else if(scenario==='failed'){
   await expect(dashboard.getByText('Holdings unavailable',{exact:true})).toBeVisible({timeout:15000});
   await expect(dashboard.getByText(/No holdings were returned/)).toHaveCount(0);
   fail=false;await dashboard.getByRole('button',{name:'Retry holdings'}).click();
   await expect(dashboard.getByText(/No holdings were returned/)).toBeVisible();
  }else if(scenario==='partial'){
   const summary=dashboard.getByRole('region',{name:'Holdings summary'});
   await expect(summary.getByText('₹200',{exact:true})).toBeVisible();
   await expect(summary.getByText('—',{exact:true})).toHaveCount(2);
   await expect(summary.locator('.negative,.positive')).toHaveCount(0);
  }else{
   const summary=dashboard.getByRole('region',{name:'Holdings summary'});
   await expect(summary.getByText('₹240',{exact:true})).toBeVisible();
   await expect(summary.getByText('+₹40',{exact:true})).toBeVisible();
   const positionsRegion=dashboard.getByRole('region',{name:'Position profit and loss'});
   await expect(positionsRegion.getByText('Positions (1)',{exact:true})).toBeVisible();
   await expect(positionsRegion.locator('output')).toHaveText('₹0');
   await expect(positionsRegion.getByText(/ZERO/)).toHaveCount(0);
  }
  await info.attach('dashboard-state',{body:await page.screenshot(),contentType:'image/png'});
  await page.evaluate(()=>{(window as any).auditSearchCount=0;window.addEventListener('kite-open-command-palette',()=>{(window as any).auditSearchCount++;});});
  const search=dashboard.getByRole('button',{name:'Search symbols, contracts and commands'});
  await search.focus();await page.keyboard.press('Enter');
  expect(await page.evaluate(()=>(window as any).auditSearchCount)).toBe(1);
 });
}
