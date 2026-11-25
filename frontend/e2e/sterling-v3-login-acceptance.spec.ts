import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

/** Browser acceptance for public routes; no real credentials or MFA secrets. */
for(const width of [320,390,768,1024,1440]){
 test(`Sterling V3 public login, typography and information routes at ${width}px`,async({page})=>{
  await serveStellarBuild(page);
  await page.setViewportSize({width,height:844});
  await page.emulateMedia({reducedMotion:'reduce'});
  await mockGuidelinesApp(page,'stellar',false,true,true);
  await page.goto('http://stellar.test/?sterling_login=1');
  await expect(page.getByRole('form',{name:'SterlingHQ login'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Sign in'})).toBeVisible();
  await expect(page.getByRole('main')).toHaveAttribute('data-login-presentation','classic');
  await expect(page.getByRole('heading',{name:/Your workspaces/})).toHaveCount(0);
  const classic=page.getByRole('button',{name:'Classic design'});
  const next=page.getByRole('button',{name:'New design'});
  await expect(classic.locator('svg')).toHaveCount(1);
  await expect(next.locator('svg')).toHaveCount(1);
  await expect(classic).toHaveAttribute('aria-pressed','true');
  await next.click();
  await expect(next).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('.sx-brand-mark')).toHaveText('S');
  await expect(page.locator('.sx-access-badge')).toHaveText('Private access');
  await expect(page.getByRole('link',{name:'Forgot password?'})).toHaveAttribute('href','/help');
  await expect(page.locator('.sx-submit-arrow')).toBeVisible();
  await expect(page.locator('.sx-checkbox-ui')).toBeVisible();
  // The native input is visually hidden; users activate its visible label.
  // Exercise real pointer and keyboard interaction without forcing a click
  // through the decorative checkbox span.
  const remember=page.getByRole('checkbox',{name:'Remember this device'});
  await expect(remember).not.toBeChecked();
  await page.getByText('Remember this device',{exact:true}).click();
  await expect(remember).toBeChecked();
  await remember.focus();
  await page.keyboard.press('Space');
  await expect(remember).not.toBeChecked();
  await page.getByText('Remember this device',{exact:true}).click();
  await expect(remember).toBeChecked();
  await expect(page.getByRole('main')).toHaveAttribute('data-login-presentation','experience');
  await expect(page.getByRole('heading',{name:/Your workspaces/})).toBeVisible();
  await expect(page.getByText('Markets, radio and TV share one home.',{exact:false})).toBeVisible();
  const intro=page.locator('.sx-auth-story');
  const panel=page.locator('.sx-auth-panel');
  if(width>=1024){
   await expect(page.locator('.sx-workspace-rail')).toBeVisible();
   const [a,b]=await Promise.all([intro.boundingBox(),panel.boundingBox()]);
   expect(a).not.toBeNull();
   expect(b).not.toBeNull();
   expect(a!.x+a!.width).toBeLessThanOrEqual(b!.x+2);
  }else{
   await expect(page.locator('.sx-workspace-rail')).toBeHidden();
   const [a,b]=await Promise.all([intro.boundingBox(),panel.boundingBox()]);
   expect(a).not.toBeNull();
   expect(b).not.toBeNull();
   expect(a!.y+a!.height).toBeLessThanOrEqual(b!.y+2);
  }
  // The preference must survive navigation without any account tokens.
  await page.reload();
  await expect(page.getByRole('main')).toHaveAttribute('data-login-presentation','experience');
  await expect(page.getByRole('checkbox')).toBeChecked();
  await expect(page.locator('.sx-public-header a[href="/about"],.sx-public-header a[href="/help"]')).toHaveCount(0);
  await expect(page.getByRole('button',{name:'New design'})).toHaveAttribute('aria-pressed','true');
  const current=await page.evaluate(()=>{
   const input=document.querySelector<HTMLInputElement>('#sterling-username');
   return {overflow:document.documentElement.scrollWidth-window.innerWidth,
    inputFont:input?Number.parseFloat(getComputedStyle(input).fontSize):0};
  });
  expect(current.overflow).toBeLessThanOrEqual(1);
  expect(current.inputFont).toBeGreaterThanOrEqual(16);
  await page.goto('http://stellar.test/about');
  await expect(page.getByRole('heading',{name:'A space that adapts to you.'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)).toBeLessThanOrEqual(1);
  await page.goto('http://stellar.test/help');
  await expect(page.getByRole('heading',{name:'Find your way back in.'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)).toBeLessThanOrEqual(1);
 });
}
