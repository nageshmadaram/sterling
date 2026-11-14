import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockStellarApp} from './fixtures/stellarFixture';
const themes=['sterling-control','sterling-control-dark'] as const;
const recovery='a'.repeat(24);
async function authFixture(page:Page,theme:typeof themes[number],enroll:boolean){
 await serveStellarBuild(page);await mockStellarApp(page,theme);
 await page.addInitScript(()=>{sessionStorage.removeItem('sterling.auth.access');sessionStorage.removeItem('sterling.auth.refresh');Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw new DOMException('Synthetic refusal','NotAllowedError');}}});});
 let verified=false,attempts=0;
 await page.route('**/api/v1/auth/me',route=>verified?route.fallback():route.fulfill({status:401,json:{detail:'Verification required'}}));
 await page.route('**/api/v1/auth/login',route=>route.fulfill({json:{challenge_token:'synthetic-control-challenge',requires_totp:true,setup_required:enroll}}));
 await page.route('**/api/v1/auth/mfa/enroll/start',route=>route.fulfill({json:{secret:'JBSWY3DPEHPK3PXP',otpauth_uri:'otpauth://totp/Sterling:synthetic?secret=JBSWY3DPEHPK3PXP&issuer=Sterling',account:'synthetic',issuer:'Sterling'}}));
 for(const endpoint of ['verify','enroll/confirm'])await page.route(`**/api/v1/auth/mfa/${endpoint}`,route=>{
  attempts++;const code=route.request().postDataJSON().code;
  if(code!=='123456'&&code!==recovery)return route.fulfill({status:401,json:{detail:'Synthetic code expired'}});
  verified=true;const session={access_token:'synthetic-verified',refresh_token:'synthetic-refresh'};
  return route.fulfill({json:enroll?{session,recovery_codes:Array.from({length:8},(_,i)=>String(i).repeat(24))}:session});
 });
 await page.goto('/?sterling_login=1');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:20000});await page.getByLabel('Username',{exact:true}).fill('synthetic');await page.getByLabel('Password',{exact:true}).fill('synthetic-password');await page.getByRole('button',{name:'Sign in',exact:true}).click();
 await expect(page.getByRole('form',{name:'Sterling authenticator verification'})).toBeVisible();
 return {attempts:()=>attempts};
}
for(const theme of themes)for(const width of [390,1440]){
 test(`${theme} ${width}: authenticator enrollment, recovery delivery and clipboard refusal`,async({page},info)=>{
  await page.setViewportSize({width,height:1000});await authFixture(page,theme,true);
  await expect(page.getByLabel('Authenticator setup secret')).toHaveValue('JBSWY3DPEHPK3PXP');
  await expect(page.locator('html')).toHaveAttribute('data-appearance',theme);
  await page.getByLabel('6-digit authenticator code').fill('123456');
  await expect(page.getByRole('heading',{name:'Save your recovery codes'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Home',exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:'Copy recovery codes',exact:true}).click();await expect(page.getByRole('status')).toContainText('Copy unavailable');
  const results=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();expect(results.violations.filter(v=>v.impact==='critical'||v.impact==='serious')).toEqual([]);
  const geometry=await page.evaluate(()=>({page:document.documentElement.scrollWidth,viewport:innerWidth}));expect(geometry.page).toBeLessThanOrEqual(geometry.viewport+1);
  await page.screenshot({path:info.outputPath('recovery-codes-synthetic.png')});
  await page.getByRole('button',{name:'I saved my recovery codes — Continue',exact:true}).click();await expect(page.getByRole('heading',{name:'Home',exact:true})).toBeVisible();await expect(page.getByLabel('One-time recovery codes')).toHaveCount(0);
 });
 test(`${theme} ${width}: expired OTP, explicit recovery and no automatic retry`,async({page})=>{
  await page.setViewportSize({width,height:1000});const fixture=await authFixture(page,theme,false);
  await page.getByLabel('6-digit authenticator code').fill('111111');await expect(page.getByRole('alert')).toContainText('Synthetic code expired');expect(fixture.attempts()).toBe(1);
  await page.getByRole('button',{name:'Recovery code',exact:true}).click();await page.getByLabel('24-character recovery code').fill(recovery);expect(fixture.attempts()).toBe(1);
  await page.getByRole('button',{name:'Verify and sign in',exact:true}).click();await expect(page.getByRole('heading',{name:'Home',exact:true})).toBeVisible();expect(fixture.attempts()).toBe(2);
 });
}
