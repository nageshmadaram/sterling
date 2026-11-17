import {expect,test} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
for(const width of [320,375,768,960,1440])for(const theme of ['light','dark']){
  test(`manual European model ${theme} ${width}`,async({page})=>{
    const requests:string[]=[];
    await page.route('**/api/**',route=>{requests.push(route.request().method());return route.abort();});
    await page.setViewportSize({width,height:1000});
    await page.emulateMedia({colorScheme:theme==='dark'?'dark':'light',reducedMotion:'reduce'});
    await page.goto('/e2e/independent-research/index.html');
    await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
    await page.getByText('Manual European option valuation, Greeks and IV',{exact:true}).click();
    await page.getByLabel('Model option type',{exact:true}).selectOption('call');
    for(const [label,value]of [['Model spot price (₹/unit)','100'],['Model strike (₹)','100'],['Remaining calendar days','365'],['Annual continuously compounded rate (%)','5'],['Annual continuous yield (%)','0'],['Annual volatility (%)','20']])
      await page.getByLabel(label,{exact:true}).fill(value);
    await page.getByRole('button',{name:'Calculate manual model'}).focus();await page.keyboard.press('Enter');
    await expect(page.getByRole('region',{name:'Manual model results'})).toBeVisible();
    await expect(page.getByText('10.45058357',{exact:true})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
    expect((await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa']).analyze()).violations).toEqual([]);
    await test.info().attach('manual-model',{body:await page.locator('.independent-payoff-model').screenshot(),contentType:'image/png'});
    await page.getByLabel('Annual continuously compounded rate (%)',{exact:true}).fill('0');
    await expect(page.getByRole('region',{name:'Manual model results'})).toHaveCount(0);
    await page.getByLabel('Model input basis',{exact:true}).selectOption('premium');
    await page.getByLabel('Manual option premium (₹/unit)',{exact:true}).fill('7.96556746');
    await page.getByRole('button',{name:'Calculate manual model'}).click();
    await expect(page.getByText('Estimated annual IV (%)',{exact:true})).toBeVisible();
    await page.getByLabel('Manual option premium (₹/unit)',{exact:true}).fill('100');
    await page.getByRole('button',{name:'Calculate manual model'}).click();
    await expect(page.getByRole('alert')).toBeVisible();
    await expect(page.getByRole('region',{name:'Manual model results'})).toHaveCount(0);
    expect(requests).toEqual([]);
  });
}
