import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const origin='http://127.0.0.1:5198',backend='http://127.0.0.1:8018';
async function add(page:Page,broker='Upstox',name='Personal research'){
  await page.getByRole('button',{name:'Add broker account',exact:true}).click();
  await page.getByRole('button',{name:broker,exact:true}).click();
  await page.getByLabel('Connection name',{exact:true}).fill(name);
  await page.getByLabel('Expected broker client ID',{exact:true}).fill('CLIENT1');
  if(broker!=='Dhan'){
    await page.getByLabel('Broker app key',{exact:true}).fill('synthetic-app-key');
    await page.getByLabel('Broker app secret',{exact:true}).fill('synthetic-app-secret');
  }
  await page.getByRole('button',{name:'Save account securely',exact:true}).click();
  await expect(page.getByText('Account saved. Connect below to verify its broker identity.')).toBeVisible();
}

for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`native broker and research journey ${theme} ${width}`,async({page,request,context})=>{
    const reset=await request.post(backend+'/fixture/reset'),fixture=await reset.json();await page.clock.install({time:new Date(fixture.now_ms)});
    await page.setViewportSize({width,height:1000});await page.emulateMedia({reducedMotion:'reduce'});
    const errors:string[]=[],writes:string[]=[];page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(r.method()!=='GET'&&r.url().includes('/api/')&&!r.url().includes('/brokers')&&!r.url().includes('/fixture/'))writes.push(r.url());});
    await page.goto('/e2e/native-brokers/index.html');await page.evaluate(t=>document.documentElement.dataset.theme=t,theme);
    await page.getByRole('button',{name:'Brokers & sources',exact:true}).click();
    await expect(page.getByRole('heading',{name:/One workspace/})).toBeVisible();
    await test.info().attach('connections-empty',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    await add(page);
    await page.getByRole('button',{name:'Prepare secure sign-in',exact:true}).click();
    await expect(page.getByRole('link',{name:'Continue to Upstox'})).toBeVisible();
    await context.route(/^https:\/\/api\.upstox\.com\/v2\/login\/authorization\/dialog\?/,async route=>{
      const state=new URL(route.request().url()).searchParams.get('state');
      await route.fulfill({contentType:'text/html',body:'<!doctype html><html lang="en"><title>Synthetic broker</title><h1>Synthetic broker consent</h1><a href="'+origin+'/api/v1/brokers/oauth/upstox/callback?state='+state+'&code=synthetic-code">Confirm synthetic broker login</a></html>'});
    });
    const popupPromise=page.waitForEvent('popup');await page.getByRole('link',{name:'Continue to Upstox'}).click();const popup=await popupPromise;
    await popup.getByRole('link',{name:'Confirm synthetic broker login'}).click();
    await expect(popup.getByRole('region',{name:'Upstox research workspace',exact:true})).toBeVisible();
    expect(new URL(popup.url()).searchParams.has('broker_connection')).toBe(false);
    await popup.close();
    await page.getByRole('button',{name:'Refresh status',exact:true}).click();await expect(page.getByText('Verified session',{exact:true})).toBeVisible();
    const centerAudit=await new AxeBuilder({page}).include('[aria-label="Broker connection center"]').analyze();expect(centerAudit.violations.filter(v=>['serious','critical'].includes(v.impact??''))).toEqual([]);
    await test.info().attach('connected-account',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    await page.getByRole('button',{name:'Use for research',exact:true}).click();
    await page.getByLabel('Capture expiry (optional)',{exact:true}).fill(fixture.expiry);
    for(let i=1;i<=3;i++){await page.getByRole('button',{name:'Capture OI / IV observation',exact:true}).click();await expect(page.getByText(new RegExp(i+' stored observations for NIFTY'))).toBeVisible();}
    await page.getByText('OI build-up scanner and derived flow tape',{exact:true}).click();await expect(page.getByRole('table',{name:/Derived observation changes/})).toContainText('LB');
    await page.getByText('Volume spikes and unusual-activity screen',{exact:true}).click();await expect(page.getByText(/interval volume 300 vs 100, 3×/).first()).toBeVisible();
    await page.getByText('Straddles and strangles',{exact:true}).click();await expect(page.getByRole('img',{name:/Recorded strangle premium/})).toBeVisible();
    await page.getByText('Max-pain curve and PCR',{exact:true}).click();await expect(page.getByRole('img',{name:/OI-weighted intrinsic/})).toBeVisible();
    await page.getByText('Greeks and GEX / DEX / VEX / CEX model proxies',{exact:true}).click();
    await page.getByLabel('Exposure annual rate (%)',{exact:true}).fill('0');await page.getByLabel('Exposure continuous yield (%)',{exact:true}).fill('0');
    await page.getByRole('combobox',{name:'Assumed provider OI units',exact:true}).selectOption('contracts');await page.getByRole('combobox',{name:'Assumed position direction',exact:true}).selectOption('calls-long-puts-short');
    await page.getByRole('combobox',{name:'Exposure volatility input',exact:true}).selectOption('manual');await page.getByLabel('Exposure manual volatility (%)',{exact:true}).fill('20');await page.getByRole('button',{name:'Calculate model proxies',exact:true}).click();
    await expect(page.getByRole('region',{name:'Model exposure results'})).toBeVisible();
    await page.getByLabel('Gamma-profile lower spot',{exact:true}).fill('80');await page.getByLabel('Gamma-profile upper spot',{exact:true}).fill('120');await page.getByRole('button',{name:'Calculate gamma profile and flips',exact:true}).click();
    if(width<=375){const scroller=page.getByRole('region',{name:'Model Greeks table scroll area',exact:true});await scroller.focus();await scroller.press('ArrowRight');await expect.poll(()=>scroller.evaluate(el=>el.scrollLeft)).toBeGreaterThan(0);}
    const modelAudit=await new AxeBuilder({page}).include('[aria-label="Model exposure results"]').analyze();expect(modelAudit.violations.filter(v=>['serious','critical'].includes(v.impact??''))).toEqual([]);
    await test.info().attach('research-model',{body:await page.getByRole('region',{name:'Model exposure results'}).screenshot(),contentType:'image/png'});
    await test.info().attach('research-chain',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    await page.getByRole('button',{name:'Call 100 history',exact:true}).click();await page.getByLabel('Option history from',{exact:true}).fill(fixture.today);await page.getByLabel('Option history to',{exact:true}).fill(fixture.today);await page.getByRole('button',{name:'Fetch verified option history',exact:true}).click();await expect(page.getByRole('heading',{name:/Provider historical OI/})).toBeVisible();
    await page.getByRole('button',{name:'Capture futures curve',exact:true}).click();await expect(page.getByRole('table',{name:/Recorded futures curve/})).toContainText('UPSTOX-NFO-52000');
    await page.getByText('Find a contract and save historical OI',{exact:true}).click();await page.getByRole('button',{name:'Find verified contracts',exact:true}).click();await expect(page.getByLabel('Verified research contract',{exact:true})).toBeVisible();await page.getByLabel('Verified research contract',{exact:true}).selectOption({index:1});await page.getByLabel('Contract OI from',{exact:true}).fill(fixture.today);await page.getByLabel('Contract OI to',{exact:true}).fill(fixture.today);await page.getByLabel('Contract OI interval',{exact:true}).selectOption('15minute');await page.getByRole('button',{name:'Fetch and save contract OI',exact:true}).click();await expect(page.getByRole('heading',{name:/Provider historical OI · UPSTOX-NFO-/})).toBeVisible();
    await page.getByLabel('Participant report date',{exact:true}).fill(fixture.today);await page.getByRole('button',{name:'Fetch official NSE participant report',exact:true}).click();await expect(page.getByRole('table',{name:/Participant-wise open interest/})).toContainText('FII');
    const finalAudit=await new AxeBuilder({page}).include('[aria-label="Upstox research workspace"]').analyze();expect(finalAudit.violations.filter(v=>['serious','critical'].includes(v.impact??''))).toEqual([]);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await test.info().attach('research-history',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    await page.getByRole('button',{name:'Fixture switch Sterling user',exact:true}).click();await page.getByRole('button',{name:'Brokers & sources',exact:true}).click();await expect(page.getByText('Your next market view starts here.')).toBeVisible();await expect(page.getByText('Personal research',{exact:true})).toHaveCount(0);
    expect(writes).toEqual([]);expect(errors).toEqual([]);
  });
}

for(const width of [320,1440])for(const theme of ['light','dark'])test(`Dhan historical contract research ${theme} ${width}`,async({page,request})=>{
  const fixture=await (await request.post(backend+'/fixture/reset')).json();await page.clock.install({time:new Date(fixture.now_ms)});await page.setViewportSize({width,height:1000});await page.goto('/e2e/native-brokers/index.html');await page.evaluate(t=>document.documentElement.dataset.theme=t,theme);await page.getByRole('button',{name:'Brokers & sources',exact:true}).click();await add(page,'Dhan','Dhan research');
  await page.getByLabel('Dhan access token',{exact:true}).fill('synthetic-dhan-token');await page.getByRole('button',{name:'Verify & connect',exact:true}).click();await expect(page.getByText('Verified session',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Use for research',exact:true}).click();await expect(page.getByRole('region',{name:'Dhan research workspace'})).toBeVisible();await expect(page.getByRole('button',{name:'Capture OI / IV observation',exact:true})).toBeDisabled();await expect(page.getByText(/Live chain and futures capture require OI observation timestamps/)).toBeVisible();
  await page.getByText('Find a contract and save historical OI',{exact:true}).click();
  for(const kind of ['future','option']){
    await page.getByLabel('Contract type',{exact:true}).selectOption(kind);if(kind==='option')await page.getByLabel('Contract lookup expiry (required)',{exact:true}).fill(fixture.expiry);
    await page.getByRole('button',{name:'Find verified contracts',exact:true}).click();await page.getByLabel('Verified research contract',{exact:true}).selectOption({index:1});await page.getByLabel('Contract OI from',{exact:true}).fill(fixture.today);await page.getByLabel('Contract OI to',{exact:true}).fill(fixture.today);await page.getByLabel('Contract OI interval',{exact:true}).selectOption('15minute');await page.getByRole('button',{name:'Fetch and save contract OI',exact:true}).click();await expect(page.getByRole('heading',{name:'Provider historical OI · DHAN-NFO-'+(kind==='future'?'51000':'52000'),exact:true})).toBeVisible();
  }
  await expect(page.getByRole('img',{name:'Historical contract open interest',exact:true})).toBeVisible();
  await page.getByLabel('Contract type',{exact:true}).selectOption('future');await page.getByLabel('Contract lookup expiry (optional)',{exact:true}).fill('');await page.getByRole('button',{name:'Find verified contracts',exact:true}).click();await page.getByLabel('Verified research contract',{exact:true}).selectOption('DHAN-NFO-51001');await page.getByRole('button',{name:'Fetch and save contract OI',exact:true}).click();await expect(page.getByRole('heading',{name:'Provider historical OI · DHAN-NFO-51001',exact:true})).toBeVisible();await page.getByText('Compare historical futures expiries',{exact:true}).click();await page.getByLabel('Second futures history',{exact:true}).selectOption({index:1});await expect(page.getByRole('status').filter({hasText:'Historical calendar comparison'})).toContainText('DHAN-NFO-51000');await expect(page.getByRole('table',{name:/Exactly matched historical futures candles/})).toContainText('5');await expect(page.getByRole('img',{name:'Historical far-minus-near calendar spread',exact:true})).toBeVisible();
  const audit=await new AxeBuilder({page}).include('[aria-label="Dhan research workspace"]').analyze();expect(audit.violations.filter(v=>['serious','critical'].includes(v.impact??''))).toEqual([]);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await test.info().attach('dhan-contract-history',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
});

test('unowned broker callback hints do not select another research account',async({page,request})=>{
  await request.post(backend+'/fixture/reset');await page.goto('/e2e/native-brokers/index.html?broker_connection=BRK-'+ 'f'.repeat(24)+'&broker_result=connected');await expect(page.getByRole('alert')).toContainText('not owned');await expect(page.getByRole('region',{name:/Upstox research workspace/})).toHaveCount(0);
});

test('FYERS browser login remains bound to its expected client and owned return',async({page,request,context})=>{
  await request.post(backend+'/fixture/reset');await page.goto('/e2e/native-brokers/index.html');await page.getByRole('button',{name:'Brokers & sources',exact:true}).click();await add(page,'FYERS','FYERS research');
  await page.getByRole('button',{name:'Prepare secure sign-in',exact:true}).click();
  await context.route(/^https:\/\/api-t1\.fyers\.in\/api\/v3\/generate-authcode\?/,async route=>{const state=new URL(route.request().url()).searchParams.get('state');await route.fulfill({contentType:'text/html',body:'<!doctype html><html lang="en"><title>Synthetic FYERS</title><a href="'+origin+'/api/v1/brokers/oauth/fyers/callback?state='+state+'&auth_code=synthetic-code">Confirm synthetic FYERS login</a></html>'});});
  const next=page.waitForEvent('popup');await page.getByRole('link',{name:'Continue to FYERS'}).click();const popup=await next;await popup.getByRole('link',{name:'Confirm synthetic FYERS login'}).click();await expect(popup.getByRole('region',{name:'FYERS research workspace'})).toBeVisible();await popup.close();
  await page.getByRole('button',{name:'Refresh status',exact:true}).click();await expect(page.getByText('Verified session',{exact:true})).toBeVisible();
});

test('administrator explicitly revokes and restores native broker login permission',async({page,request})=>{
  await request.post(backend+'/fixture/reset');await page.goto('/e2e/native-brokers/index.html');await page.getByRole('button',{name:'Fixture administrator',exact:true}).click();await page.getByRole('button',{name:'Manage broker access',exact:true}).click();
  const alice=page.locator('.broker-access__row').filter({hasText:'synthetic-policy-alice'});await alice.getByRole('button',{name:'Revoke broker login',exact:true}).click();await expect(alice.getByText('Multi-broker login not allowed',{exact:true})).toBeVisible();
  await alice.getByRole('button',{name:'Allow broker login',exact:true}).click();await expect(alice.getByText('Multi-broker login allowed',{exact:true})).toBeVisible();
});
