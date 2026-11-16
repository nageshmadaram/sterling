import {expect,test} from '@playwright/test';
for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`mounted exchange and account isolation ${theme} ${width}`,async({page})=>{
    const reads:string[]=[];const writes:string[]=[];
    await page.route('**/api/**',async route=>{
      const request=route.request();const url=new URL(request.url());
      if(request.method()!=='GET')writes.push(request.method());
      let data:unknown={};
      if(url.pathname.endsWith('/status'))data={account_id:'broker-a',connected:true};
      if(url.pathname.endsWith('/research-futures')){
        reads.push(url.searchParams.get('exchange')!);
        const exchange=url.searchParams.get('exchange')!;
        data={account_id:url.searchParams.get('account_id'),exchange,source:'authenticated_broker_instrument_master',
          listing_scope:'all_rows_in_returned_broker_master',count:1,master_rows:1,
          instruments:[{exchange,segment:exchange+'-FUT',instrument_type:'FUT',name:exchange==='NFO'?'NIFTY':'SENSEX',
            tradingsymbol:exchange==='NFO'?'NIFTYNOV':'SENSEXNOV',expiry:'2099-11-26'}]};
      }
      await route.fulfill({json:data});
    });
    await page.setViewportSize({width,height:1000});
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto('/e2e/options-research/index.html');
    await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByRole('button',{name:'Load All F&O',exact:true}).click();
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toBeVisible();
    await page.getByRole('checkbox',{name:'BFO',exact:true}).uncheck();
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toHaveCount(0);
    await page.getByRole('button',{name:'Refresh universe',exact:true}).click();
    await expect.poll(()=>reads.length).toBe(3);
    expect(reads).toEqual(['NFO','BFO','NFO']);
    await page.getByRole('checkbox',{name:'NFO',exact:true}).uncheck();
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toHaveCount(0);
    await page.getByRole('button',{name:'Refresh universe',exact:true}).click();
    expect(reads).toHaveLength(3);
    await page.getByRole('button',{name:'Fixture switch account'}).click();
    await expect(page.getByRole('button',{name:'Load All F&O',exact:true})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    const beforePayoff=reads.length;
    await page.getByRole('button',{name:'Expiry payoff',exact:true}).click();
    await expect(page.getByRole('heading',{name:'Expiry payoff laboratory'})).toBeVisible();
    await page.getByLabel('Strategy underlying').fill('NIFTY');
    await page.getByRole('button',{name:'All F&O',exact:true}).click();
    await page.getByRole('button',{name:'Expiry payoff',exact:true}).click();
    await expect(page.getByLabel('Strategy underlying')).toHaveValue('NIFTY');
    expect(reads).toHaveLength(beforePayoff);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    expect(writes).toEqual([]);
    await test.info().attach('viewport',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
  });
}

for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`storage failure keeps cached venues excluded ${theme} ${width}`,async({page})=>{
    const reads:string[]=[];const writes:string[]=[];const errors:string[]=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.route('**/api/**',async route=>{
      const request=route.request();const url=new URL(request.url());if(request.method()!=='GET')writes.push(request.method());
      let data:unknown={};
      if(url.pathname.endsWith('/status'))data={account_id:'broker-a',connected:true};
      if(url.pathname.endsWith('/research-futures')){
        const exchange=url.searchParams.get('exchange')!;reads.push(exchange);
        data={account_id:url.searchParams.get('account_id'),exchange,source:'authenticated_broker_instrument_master',
          listing_scope:'all_rows_in_returned_broker_master',count:1,master_rows:1,
          instruments:[{exchange,segment:exchange+'-FUT',instrument_type:'FUT',name:exchange==='NFO'?'NIFTY':'SENSEX',
            tradingsymbol:exchange==='NFO'?'NIFTYNOV':'SENSEXNOV',expiry:'2099-11-26'}]};
      }
      await route.fulfill({json:data});
    });
    await page.setViewportSize({width,height:1000});await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto('/e2e/options-research/index.html');await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByRole('button',{name:'Core (NSE, NFO, BSE, BFO)',exact:true}).click();
    await page.getByRole('button',{name:'Load All F&O',exact:true}).click();
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toBeVisible();
    await page.getByRole('button',{name:'Fixture block exchange saving',exact:true}).click();
    await page.getByRole('checkbox',{name:'BFO',exact:true}).uncheck();
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toHaveCount(0);
    await expect(page.getByRole('group',{name:'Exchange filters'}).getByRole('status')).toContainText('Saving could not be confirmed');
    expect(await page.evaluate(()=>JSON.parse(localStorage.getItem('sterling:kite:exchange-filter:v1')!))).toContain('BFO');
    await page.getByRole('button',{name:'Refresh universe',exact:true}).click();
    await expect.poll(()=>reads.length).toBe(3);expect(reads).toEqual(['NFO','BFO','NFO']);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await test.info().attach('session-warning',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    await page.getByRole('button',{name:'Fixture restore saving',exact:true}).click();
    await page.getByRole('button',{name:'Retry saving exchange filters',exact:true}).click();
    await expect(page.getByRole('group',{name:'Exchange filters'}).getByRole('status')).toHaveCount(0);
    expect(await page.evaluate(()=>JSON.parse(localStorage.getItem('sterling:kite:exchange-filter:v1')!))).not.toContain('BFO');
    await page.reload();await page.getByRole('button',{name:'Load All F&O',exact:true}).click();
    await expect(page.getByRole('button',{name:/NIFTY NFO · nearest/})).toBeVisible();
    await expect(page.getByRole('button',{name:/SENSEX BFO · nearest/})).toHaveCount(0);
    expect(reads).toEqual(['NFO','BFO','NFO','NFO']);expect(errors).toEqual([]);expect(writes).toEqual([]);
  });
}

test('a native cross-tab change resolves a session choice whose original storage could not be read',async({page,context})=>{
  await context.route('**/api/**',route=>route.fulfill({json:{account_id:'broker-a',connected:true}}));
  await page.goto('/e2e/options-research/index.html');
  await page.evaluate(()=>{
    const original=Storage.prototype.getItem;
    (window as any).restoreExchangeRead=()=>{Storage.prototype.getItem=original;};
    Storage.prototype.getItem=function(key){
      if(key==='sterling:kite:exchange-filter:v1')throw new DOMException('Synthetic denied read','SecurityError');
      return original.call(this,key);
    };
  });
  await page.getByRole('checkbox',{name:'BFO',exact:true}).uncheck();
  await expect(page.getByRole('group',{name:'Exchange filters'}).getByRole('status')).toContainText('Saving could not be confirmed');
  await page.evaluate(()=>(window as any).restoreExchangeRead());
  const other=await context.newPage();
  await other.goto('/e2e/options-research/index.html');
  await other.evaluate(()=>localStorage.setItem('sterling:kite:exchange-filter:v1',JSON.stringify(['BFO'])));
  await expect(page.getByRole('checkbox',{name:'BFO',exact:true})).toBeChecked();
  await expect(page.getByRole('checkbox',{name:'NFO',exact:true})).not.toBeChecked();
  await expect(page.getByRole('group',{name:'Exchange filters'}).getByRole('status')).toHaveCount(0);
  await other.close();
});
