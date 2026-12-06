import {expect,test} from '@playwright/test';

for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`India midnight universe rollover ${theme} ${width}`,async({page})=>{
    const reads:string[]=[];const writes:string[]=[];
    await page.clock.install({time:new Date('2099-11-26T18:29:00Z')});
    // Hold time before mounting: real page startup must not consume the last
    // second before midnight and bypass the pre-rollover assertion.
    await page.clock.setFixedTime(new Date('2099-11-26T18:29:59Z'));
    await page.route('**/api/**',async route=>{
      const request=route.request(),url=new URL(request.url());
      if(request.method()!=='GET')writes.push(request.method());
      let data:unknown={};
      if(url.pathname.endsWith('/status'))data={account_id:'broker-a',connected:true};
      if(url.pathname.endsWith('/research-futures')){
        const exchange=url.searchParams.get('exchange')!;
        reads.push(exchange);
        const name=exchange==='NFO'?'NIFTY':'SENSEX';
        data={account_id:url.searchParams.get('account_id'),exchange,
          source:'authenticated_broker_instrument_master',listing_scope:'all_rows_in_returned_broker_master',
          count:2,master_rows:2,instruments:[
            {exchange,segment:exchange+'-FUT',instrument_type:'FUT',name,tradingsymbol:name+'NOV',expiry:'2099-11-26'},
            {exchange,segment:exchange+'-FUT',instrument_type:'FUT',name,tradingsymbol:name+'DEC',expiry:'2099-12-31'},
          ]};
      }
      await route.fulfill({json:data});
    });
    await page.setViewportSize({width,height:1000});
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto('/e2e/options-research/index.html');
    await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByRole('button',{name:'Load All F&O',exact:true}).click();
    const near=page.getByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/});
    const far=page.getByRole('button',{name:/NIFTY NFO · nearest future 2099-12-31/});
    await expect(near).toBeVisible();
    await page.clock.setFixedTime(new Date('2099-11-26T18:30:01Z'));
    await page.clock.runFor(30_000);
    await expect(near).toHaveCount(0);
    await expect(far).toBeVisible();
    // Eligibility changes alone must not start a broker request.
    expect(reads).toHaveLength(2);
    await page.getByRole('button',{name:'Refresh universe',exact:true}).click();
    await expect.poll(()=>reads.length).toBe(4);
    await expect(far).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await test.info().attach('rolled-universe',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    // Simulate a suspended clock without running intervals; browser resume catches up.
    await page.clock.setSystemTime(new Date('2100-01-01T04:30:00Z'));
    await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
    await expect(far).toHaveCount(0);
    expect(reads).toHaveLength(4);
    expect(writes).toEqual([]);
  });
}
