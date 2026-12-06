import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
const master=(exchange:string,account:string)=>({account_id:account,exchange,
  source:'authenticated_broker_instrument_master',listing_scope:'all_rows_in_returned_broker_master',count:1,master_rows:1,
  instruments:[{exchange,segment:exchange+'-FUT',instrument_type:'FUT',name:exchange==='NFO'?'NIFTY':'SENSEX',
    tradingsymbol:exchange==='NFO'?'NIFTYNOV':'SENSEXNOV',expiry:'2099-11-26'}]});
for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`master refresh and cache admission ${theme} ${width}`,async({page})=>{
    let failNfo=false;let activeAccount='broker-a';const reads:Array<{account:string;exchange:string}>=[];const writes:string[]=[];
    const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/api/**',async route=>{
      const request=route.request(),url=new URL(request.url());if(request.method()!=='GET')writes.push(request.method());
      if(url.pathname.endsWith('/status'))return route.fulfill({json:{account_id:activeAccount,connected:true}});
      if(url.pathname.endsWith('/research-futures')){
        const exchange=url.searchParams.get('exchange')!,account=url.searchParams.get('account_id')!;reads.push({account,exchange});
        if(exchange==='NFO'&&failNfo)return route.fulfill({status:503,json:{detail:'Synthetic source unavailable'}});
        return route.fulfill({json:master(exchange,account)});
      }
      return route.fulfill({json:{}});
    });
    await page.setViewportSize({width,height:1000});await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto('/e2e/options-research/index.html');await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByRole('button',{name:'Load All F&O',exact:true}).click();
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toBeVisible();
    await expect(page.getByText(/matching futures underlyings \(broker-master listings enumerated\)/)).toBeVisible();
    failNfo=true;await page.getByRole('button',{name:'Refresh universe',exact:true}).click();
    await expect(page.getByRole('alert')).toContainText('Its cached instruments are hidden');
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toHaveCount(0);
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toBeVisible();
    await expect(page.getByText(/matching futures underlyings \(broker-master listings enumerated\)/)).toHaveCount(0);
    await page.getByRole('button',{name:'Futures Flow',exact:true}).click();
    await expect(page.getByText(/Universe incomplete or not verified/)).toBeVisible();
    await page.getByRole('button',{name:'All F&O',exact:true}).click();
    failNfo=false;await page.getByRole('button',{name:'Refresh universe',exact:true}).click();
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(0);
    await expect(page.getByText(/matching futures underlyings \(broker-master listings enumerated\)/)).toBeVisible();
    await page.getByRole('button',{name:'Fixture change cached master account',exact:true}).click();
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toHaveCount(0);
    await expect(page.getByRole('alert')).toContainText('could not be verified');expect(reads).toHaveLength(6);
    const contrast=await new AxeBuilder({page}).include('.options-lab [role="alert"]').withRules(['color-contrast']).analyze();expect(contrast.violations).toEqual([]);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await test.info().attach('rejected-master-scope',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    activeAccount='broker-b';await page.getByRole('button',{name:'Fixture switch account',exact:true}).click();
    await expect(page.getByRole('button',{name:'Load All F&O',exact:true})).toBeVisible();
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toHaveCount(0);
    await page.getByRole('button',{name:'Load All F&O',exact:true}).click();
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toBeVisible();
    expect(reads.slice(6).map(x=>x.account)).toEqual(['broker-b','broker-b']);expect(writes).toEqual([]);expect(errors).toEqual([]);
  });
}
for(const [width,theme] of [[320,'light'],[320,'dark'],[1440,'light']] as const){
  test(`cached chain account admission ${theme} ${width}`,async({page})=>{
    const writes:string[]=[];
    await page.route('**/api/**',async route=>{
      const request=route.request(),url=new URL(request.url());if(request.method()!=='GET')writes.push(request.method());
      if(url.pathname.endsWith('/status'))return route.fulfill({json:{account_id:'broker-a',connected:true}});
      if(url.pathname.endsWith('/research-option-chain')){
        const symbol=url.searchParams.get('underlying')!;
        return route.fulfill({json:{account_id:'broker-a',underlying:symbol,option_exchange:symbol==='SENSEX'?'BFO':'NFO',research_adapter_version:1,
          oldest_quote_timestamp_ms:Date.now(),spot:80000,atm_strike:80000,strike_step:100,
          expiries:[{date:'2099-11-26',label:'26 Nov',dte:1}],chain:{'2099-11-26':[{strike:80000,call:{oi:100},put:{oi:200}}]}}});
      }
      return route.fulfill({json:{}});
    });
    await page.setViewportSize({width,height:1000});await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto('/e2e/options-research/index.html');await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByRole('button',{name:'Chain & OI',exact:true}).click();
    await page.getByRole('textbox',{name:'Underlying symbol',exact:true}).fill('SENSEX');
    await page.getByRole('button',{name:'Inspect',exact:true}).click();await expect(page.getByText('2.000',{exact:true})).toBeVisible();
    await page.getByRole('button',{name:'Fixture change cached chain account',exact:true}).click();
    await expect(page.getByText('2.000',{exact:true})).toHaveCount(0);
    await expect(page.getByRole('alert').filter({hasText:'different account or options exchange'})).toBeVisible();
    const contrast=await new AxeBuilder({page}).include('.options-lab [role="alert"]').withRules(['color-contrast']).analyze();expect(contrast.violations).toEqual([]);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);expect(writes).toEqual([]);
    await test.info().attach('rejected-chain-account',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
  });
}
