import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`actual research HTTP and SQLite workflows ${theme} ${width}`,async({page,request})=>{
    const reset=await request.post('http://127.0.0.1:8017/fixture/reset');const fixture=await reset.json();
    const badWrites:string[]=[],errors:string[]=[];
    page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()!=='GET'&&r.url().includes('/api/')&&!r.url().includes('/research-workspace/'))badWrites.push(r.url());});
    await page.setViewportSize({width,height:1000});await page.emulateMedia({reducedMotion:'reduce'});
    await page.goto('/e2e/options-research/index.html');await page.evaluate(t=>document.documentElement.dataset.theme=t,theme);
    await expect(page.getByRole('button',{name:'Expiry payoff',exact:true})).toHaveCount(0);
    await page.getByRole('button',{name:'Research history',exact:true}).click();
    const capture=page.getByRole('button',{name:'Capture OI / IV observation',exact:true});
    for(let i=1;i<=3;i++){await capture.click();await expect(page.getByText(new RegExp(i+' stored observations for NIFTY'))).toBeVisible();}
    await page.getByText('OI build-up scanner and derived flow tape',{exact:true}).click();
    await expect(page.getByRole('table',{name:/Derived observation changes/})).toContainText('LB');
    await page.getByText('Volume spikes and unusual-activity screen',{exact:true}).click();await expect(page.getByText(/OPT100CE: interval volume 300 vs 100, 3×/)).toBeVisible();
    await page.getByText('Straddles and strangles',{exact:true}).click();await expect(page.getByText('Straddle premium sum: 13',{exact:true})).toBeVisible();await expect(page.getByRole('img',{name:/Recorded strangle premium by call strike/})).toBeVisible();
    await page.getByText('Greeks and GEX / DEX / VEX / CEX model proxies',{exact:true}).click();
    await page.getByLabel('Exposure annual rate (%)',{exact:true}).fill('0');await page.getByLabel('Exposure continuous yield (%)',{exact:true}).fill('0');
    await page.getByRole('combobox',{name:'Assumed provider OI units',exact:true}).selectOption('contracts');await page.getByRole('combobox',{name:'Assumed position direction',exact:true}).selectOption('calls-long-puts-short');
    await page.getByRole('combobox',{name:'Exposure volatility input',exact:true}).selectOption('reported');await page.getByRole('button',{name:'Calculate model proxies',exact:true}).click();
    await expect(page.getByRole('alert')).toContainText('complete IV');
    await page.getByRole('combobox',{name:'Exposure volatility input',exact:true}).selectOption('manual');await page.getByLabel('Exposure manual volatility (%)',{exact:true}).fill('20');await page.getByRole('button',{name:'Calculate model proxies',exact:true}).click();
    await expect(page.getByRole('region',{name:'Model exposure results'})).toBeVisible();if(width<=375){const tableScroll=page.getByRole('region',{name:'Model Greeks table scroll area',exact:true});await tableScroll.focus();await tableScroll.press('ArrowRight');await expect.poll(()=>tableScroll.evaluate(el=>el.scrollLeft)).toBeGreaterThan(0);await tableScroll.press('ArrowLeft');await expect.poll(()=>tableScroll.evaluate(el=>el.scrollLeft)).toBe(0);}const exposureAudit=await new AxeBuilder({page}).include('[aria-label="Model exposure results"]').analyze();expect(exposureAudit.violations.filter(v=>['serious','critical'].includes(v.impact??''))).toEqual([]);
    await page.getByLabel('Gamma-profile lower spot').fill('80');await page.getByLabel('Gamma-profile upper spot').fill('120');await page.getByRole('button',{name:'Calculate gamma profile and flips',exact:true}).click();await expect(page.getByText(/Sampled model gamma-flip estimates/)).toBeVisible();await test.info().attach('exposure-panel',{body:await page.getByRole('region',{name:'Model exposure results'}).screenshot(),contentType:'image/png'});
    await page.getByRole('button',{name:'Load saved F&O screener',exact:true}).click();await expect(page.getByRole('table',{name:'Captured F&O expiry observations'})).toContainText('NIFTY');
    await page.getByRole('button',{name:'Call 100 history',exact:true}).click();await page.getByLabel('Option history from',{exact:true}).fill(fixture.history_day);await page.getByLabel('Option history to',{exact:true}).fill(fixture.history_day);await page.getByRole('button',{name:'Fetch verified option history',exact:true}).click();await expect(page.getByText(/4 stored observations for NIFTY/)).toBeVisible();await expect(page.getByRole('heading',{name:/Provider historical OI · OPT100CE/})).toBeVisible();
    await page.getByRole('button',{name:'Capture futures curve',exact:true}).click();await expect(page.getByText(/5 stored observations for NIFTY/)).toBeVisible();await expect(page.getByRole('table',{name:/Recorded futures curve/})).toContainText('NIFTYNEAR');await expect(page.getByRole('meter',{name:'Deferred-contract OI share'})).toHaveAttribute('value','50');
    await page.getByText('Fetch provider historical futures OI',{exact:true}).click();await page.getByRole('combobox',{name:'Historical futures contract',exact:true}).selectOption('NIFTYNEAR');await page.getByLabel('From date',{exact:true}).fill(fixture.history_day);await page.getByLabel('To date',{exact:true}).fill(fixture.history_day);await page.getByRole('button',{name:'Fetch and save historical OI',exact:true}).click();await expect(page.getByText(/6 stored observations for NIFTY/)).toBeVisible();
    await page.getByLabel('Participant report date',{exact:true}).fill(fixture.today);await page.getByRole('button',{name:'Fetch official NSE participant report',exact:true}).click();await expect(page.getByRole('table',{name:/Participant-wise open interest/})).toContainText('FII');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    const audit=await new AxeBuilder({page}).include('[aria-label="Chain and positioning history"]').analyze();expect(audit.violations.filter(v=>['serious','critical'].includes(v.impact??''))).toEqual([]);
    await test.info().attach('chain-positioning',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
    const observations=page.getByRole('combobox',{name:'Observation',exact:true});expect(await observations.locator('option').count()).toBeGreaterThan(1);
    await observations.selectOption({index:0});const first=await observations.inputValue();await expect(page.getByRole('button',{name:'Previous observation',exact:true})).toBeDisabled();
    await page.getByRole('button',{name:'Next observation',exact:true}).click();await expect(observations).not.toHaveValue(first);await page.getByRole('button',{name:'Previous observation',exact:true}).click();await expect(observations).toHaveValue(first);
    await request.post('http://127.0.0.1:8017/fixture/account-b');await page.getByRole('button',{name:'Fixture switch account',exact:true}).click();await page.getByRole('button',{name:'Research history',exact:true}).click();await page.getByRole('button',{name:'Load saved research',exact:true}).click();await expect(page.getByText(/0 stored observations for NIFTY/)).toBeVisible();await expect(page.getByRole('table',{name:/Participant-wise open interest/})).toHaveCount(0);
    expect(errors).toEqual([]);expect(badWrites).toEqual([]);
  });
}

test('BFO curve and partial F&O batch keep unavailable sources explicit',async({page,request})=>{
  await request.post('http://127.0.0.1:8017/fixture/reset');
  await page.goto('/e2e/options-research/index.html');await page.getByRole('button',{name:'Research history',exact:true}).click();
  await page.getByLabel('Research underlying',{exact:true}).fill('SENSEX');await page.getByRole('combobox',{name:'Research venue',exact:true}).selectOption('BFO');await page.getByRole('button',{name:'Load saved research',exact:true}).click();
  await expect(page.getByText(/0 stored observations for SENSEX/)).toBeVisible();await page.getByRole('button',{name:'Capture futures curve',exact:true}).click();await expect(page.getByRole('table',{name:/Recorded futures curve/})).toContainText('SENSEXNEAR');
  await page.getByLabel('F&O underlyings to capture (maximum 3)',{exact:true}).fill('SENSEX,UNKNOWN');await page.getByRole('button',{name:'Capture selected F&O batch',exact:true}).click();
  await expect(page.getByText(/SENSEX: saved · UNKNOWN: unavailable/)).toBeVisible();await expect(page.getByRole('table',{name:'Captured F&O expiry observations'})).toContainText('SENSEX');await page.getByRole('button',{name:/Inspect SENSEX/}).click();await expect(page.getByRole('region',{name:'Chain and OI studies'})).toBeVisible();
});
