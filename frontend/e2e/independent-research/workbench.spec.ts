import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`manual payoff configuration ${theme} ${width}`,async({page})=>{
    const writes:string[]=[];
    await page.route('**/api/**',route=>{writes.push(route.request().method());return route.abort();});
    await page.setViewportSize({width,height:1000});
    await page.emulateMedia({colorScheme:theme==='dark'?'dark':'light',reducedMotion:'reduce'});
    await page.goto('/e2e/independent-research/index.html');
    await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByLabel('Strategy underlying',{exact:true}).fill('NIFTY');
    await page.getByLabel('Strategy expiry date').fill('2026-12-31');
    for(const [field,value] of [['strike','100'],['premium','10'],['contracts','1'],['lot size','1'],['entry fee','0']])
      await page.getByRole('spinbutton',{name:'Leg 1 '+field,exact:true}).fill(value);
    await expect(page.getByText('Unbounded +∞',{exact:true})).toBeVisible();
    await page.getByLabel('Payoff chart maximum price').fill('150');
    await page.getByLabel('Scenario matrix expiry prices').fill('90,110,150');
    await page.getByText('Build a manual percentage stress grid',{exact:true}).click();
    await page.getByLabel('Stress reference price').fill('100');
    await page.getByLabel('Stress percentage changes').fill('-10,0,10');
    await expect(page.getByText('Preview expiry prices (₹): 90,100,110',{exact:true})).toBeVisible();
    await page.getByRole('button',{name:'Use stress prices',exact:true}).click();
    await page.getByRole('button',{name:'Cancel scenario replacement'}).click();
    await expect(page.getByLabel('Scenario matrix expiry prices')).toHaveValue('90,110,150');
    await page.getByRole('button',{name:'Use stress prices',exact:true}).click();
    await page.getByRole('button',{name:'Confirm replace scenarios'}).focus();
    await page.keyboard.press('Enter');
    await expect(page.getByLabel('Scenario matrix expiry prices')).toHaveValue('90,100,110');
    await test.info().attach('stress-preview',{body:await page.locator('.independent-payoff-stress').screenshot(),contentType:'image/png'});
    await expect(page.getByRole('img',{name:/Expiry payoff in Indian rupees/})).toBeVisible();
    await expect(page.getByRole('table')).toBeVisible();
    await page.getByText('Save or restore research assumptions',{exact:true}).click();
    await page.getByRole('button',{name:'Prepare configuration JSON'}).click();
    const saved=JSON.parse(await page.getByLabel('Research configuration JSON').inputValue());
    expect(saved.provenance).toBe('manual-unverified');
    expect(saved.scenarioPrices).toEqual([90,100,110]);
    await page.getByRole('button',{name:'Import manual configuration',exact:true}).click();
    await page.getByRole('button',{name:'Confirm import replacement'}).focus();
    await page.keyboard.press('Enter');
    await expect(page.getByLabel('Leg 1 strike',{exact:true})).toHaveValue('100');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
    const audit=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze();
    expect(audit.violations).toEqual([]);
    expect(writes).toEqual([]);
    await test.info().attach('viewport',{body:await page.screenshot({fullPage:true}),contentType:'image/png'});
  });
}
