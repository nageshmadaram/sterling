import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

/** Browser acceptance for public routes; no real credentials or MFA secrets. */
for(const width of [320,390,768,1440]){
 test(`Sterling V3 public login, typography and information routes at ${width}px`,async({page})=>{
  await serveStellarBuild(page);
  await page.setViewportSize({width,height:844});
  await page.emulateMedia({reducedMotion:'reduce'});
  await mockGuidelinesApp(page,'stellar',false,true,true);
  await page.goto('http://stellar.test/?sterling_login=1');
  await expect(page.getByRole('form',{name:'SterlingHQ login'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Sign in'})).toBeVisible();
  await expect(page.getByRole('main')).toHaveAttribute('data-login-presentation','classic');
  await expect(page.getByRole('heading',{name:/One place/})).toHaveCount(0);
  await page.getByRole('button',{name:'New',exact:true}).click();
  await expect(page.getByRole('main')).toHaveAttribute('data-login-presentation','experience');
  await expect(page.getByRole('heading',{name:/One place/})).toBeVisible();
  // The preference must survive navigation without any account tokens.
  await page.reload();
  await expect(page.getByRole('main')).toHaveAttribute('data-login-presentation','experience');
  await expect(page.getByRole('link',{name:'About',exact:true})).toBeVisible();
  const current=await page.evaluate(()=>{
   const input=document.querySelector<HTMLInputElement>('#sterling-username');
   return {overflow:document.documentElement.scrollWidth-window.innerWidth,
    inputFont:input?Number.parseFloat(getComputedStyle(input).fontSize):0};
  });
  expect(current.overflow).toBeLessThanOrEqual(1);
  expect(current.inputFont).toBeGreaterThanOrEqual(16);
  await page.getByRole('link',{name:'About',exact:true}).click();
  await expect(page.getByRole('heading',{name:'A space that adapts to you.'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)).toBeLessThanOrEqual(1);
  await page.goto('http://stellar.test/help');
  await expect(page.getByRole('heading',{name:'Find your way back in.'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)).toBeLessThanOrEqual(1);
 });
}
