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
