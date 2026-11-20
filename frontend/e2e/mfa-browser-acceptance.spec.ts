import {expect, test} from '@playwright/test';

const fakeChallenge = {challenge_token:'isolated-synthetic-challenge', requires_totp:true, setup_required:false};

async function openMfa(page: import('@playwright/test').Page, onVerify: () => void) {
  await page.route('**/api/v1/auth/login', async route => {
    await route.fulfill({status:200, contentType:'application/json',
      body: JSON.stringify(fakeChallenge)});
  });
  await page.route('**/api/v1/auth/mfa/verify', async route => {
    onVerify();
    await route.fulfill({status:401,contentType:'application/json',
      body:JSON.stringify({detail:'Synthetic code refused'})});
  });
  await page.goto('/?sterling_login=1');
  await expect(page.getByRole('form',{name:'SterlingHQ login'})).toBeVisible();
  await page.getByRole('button',{name:'Show password'}).click();
  await expect(page.getByRole('button',{name:'Hide password'})).toBeVisible();
  await page.getByLabel('Username').pressSequentially('synthetic-user');
  await page.getByLabel('Password',{exact:true}).pressSequentially('synthetic-password');
  await expect(page.getByLabel('Username')).toHaveValue('synthetic-user');
  await expect(page.getByLabel('Password',{exact:true})).toHaveValue('synthetic-password');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('form',{name:'SterlingHQ authenticator verification'})).toBeVisible();
}

test('exactly six typed digits trigger one attempt, never a retry loop',async({page})=>{
  let attempts=0;
  await openMfa(page,()=>{attempts++;});
  const input=page.getByLabel('6-digit authenticator code');
  await input.pressSequentially('12345');
  await page.waitForTimeout(450);
  expect(attempts).toBe(0);
  await input.pressSequentially('6');
  await expect.poll(()=>attempts).toBe(1);
  await page.waitForTimeout(650);
  expect(attempts).toBe(1);
  await input.press('Backspace');
  await input.pressSequentially('7');
  await expect.poll(()=>attempts).toBe(2);
});

test('recovery codes never auto-submit and remain explicitly initiated',async({page})=>{
  let attempts=0;
  await openMfa(page,()=>{attempts++;});
  await page.getByRole('button',{name:'Recovery code'}).click();
  await page.getByLabel('24-character recovery code').pressSequentially('a'.repeat(24));
  await page.waitForTimeout(450);
  expect(attempts).toBe(0);
  await page.getByRole('button',{name:'Verify and sign in'}).click();
  await expect.poll(()=>attempts).toBe(1);
});

test('start over discards an active MFA challenge without any existing session',async({page})=>{
  let attempts=0;
  await openMfa(page,()=>{attempts++;});
  await page.getByRole('button',{name:'Start over with username and password'}).click();
  await expect(page.getByRole('form',{name:'SterlingHQ login'})).toBeVisible();
  await expect(page.getByLabel('Password',{exact:true})).toHaveValue('');
  await page.waitForTimeout(400);
  expect(attempts).toBe(0);
});

test('explicit clipboard button pastes synthetic OTP and starts one verification',async({page})=>{
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      configurable:true,
      value:{readText: async()=> '12 34 56'},
    });
  });
  let attempts=0;
  await openMfa(page,()=>{attempts++;});
  await page.getByRole('button',{name:'Paste verification code'}).click();
  await expect(page.getByLabel('6-digit authenticator code')).toHaveValue('123456');
  await expect.poll(()=>attempts).toBe(1);
});

test('mobile verification app shortcut has expected platform URI without exposing a TOTP seed',async({page},testInfo)=>{
  await openMfa(page,()=>{});
  const project=testInfo.project.name;
  const launch=page.getByRole('button',{name:'Open authenticator',exact:true});
  if(project==='android-chromium-emulated' || project==='iphone-webkit-emulated') {
    await expect(launch).toHaveAttribute('href','otpauth://');
  } else {
    await expect(launch).toHaveCount(0);
  }
  // A previously enrolled user's seed is NEVER requested or included in launch URI.
  await expect(page.getByLabel('Authenticator setup secret')).toHaveCount(0);
});

test('public sign-in and verification have no repeated copy or overflowing icon rows',async({page})=>{
  await page.route('**/api/v1/auth/login',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(fakeChallenge)}));
  await page.goto('/login.html?sterling_login=1');
  await expect(page.locator('.brand')).toHaveText('STERLINGHQ');
  await expect(page.locator('.brand img')).toHaveCount(0);
  await expect(page.getByText('SECURE SIGN IN',{exact:true})).toHaveCount(0);
  await expect(page.locator('#explanation')).toBeHidden();
  await page.getByLabel('Username',{exact:true}).fill('synthetic-user');
  await page.getByLabel('Password',{exact:true}).fill('synthetic-password');
  await page.getByRole('button',{name:'Continue',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Enter your code'})).toBeVisible();
  const options=page.locator('#signin-options');
  await expect(options).toBeVisible();
  const dimensions=await options.locator('button:visible,a:visible').evaluateAll(elements=>elements.map(el=>{const r=el.getBoundingClientRect();return {top:r.top,width:r.width,height:r.height};}));
  expect(dimensions.length).toBeGreaterThanOrEqual(3);
  for(const r of dimensions){expect(r.width).toBeGreaterThanOrEqual(44);expect(r.height).toBeGreaterThanOrEqual(44);expect(Math.abs(r.top-dimensions[0].top)).toBeLessThan(1);}
  expect(await page.locator('html').evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await page.getByRole('button',{name:'Help signing in'}).click();
  await expect(page.locator('#mfa-help')).toBeVisible();
  await page.getByRole('button',{name:'Recovery code',exact:true}).click();
  await expect(page.getByLabel('24-character recovery code')).toBeVisible();
  await page.getByRole('button',{name:'Start over with username and password'}).click();
  await expect(options).toBeHidden();
});

for(const surface of ['react','public'])test(`${surface} disables Verify while paste is queued and during a slow request`,async({page})=>{
 let release!:()=>void;let attempts=0;
 await page.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{readText:async()=> '123456'}}));
 await page.route('**/api/v1/auth/login',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(fakeChallenge)}));
 await page.route('**/api/v1/auth/mfa/verify',async route=>{
  attempts++;await new Promise<void>(resolve=>{release=resolve;});
  await route.fulfill({status:401,contentType:'application/json',body:JSON.stringify({detail:'Synthetic verification refused'})});
 });
 await page.goto(surface==='public'?'/login.html?sterling_login=1':'/?sterling_login=1');
 await expect(page.getByLabel('Username',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Show password'}).click();
 await expect(page.getByRole('button',{name:'Hide password'})).toBeVisible();
 await page.getByLabel('Username',{exact:true}).pressSequentially('synthetic-user');await page.getByLabel('Password',{exact:true}).pressSequentially('synthetic-password');
 await page.getByRole('button',{name:surface==='public'?'Continue':'Sign in',exact:true}).click();
 await page.getByRole('button',{name:'Paste verification code'}).click();
 await expect(page.getByRole('button',{name:'Verifying…'})).toBeDisabled();
 await expect.poll(()=>attempts).toBe(1);
 await expect(page.getByRole('button',{name:'Verifying…'})).toBeDisabled();
 await page.getByLabel('6-digit authenticator code').press('Enter');expect(attempts).toBe(1);
 release();await expect(page.getByText('Synthetic verification refused')).toBeVisible();
 await expect(page.getByRole('button',{name:'Verify and sign in'})).toBeEnabled();
});

for(const surface of ['react','public']) {
 test(`${surface} resumes code entry after document reload without repeating password login`,async({page})=>{
  let passwords=0;let verificationChallenge='';
  await page.route('**/api/v1/auth/login',route=>{passwords++;return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(fakeChallenge)});});
  await page.route('**/api/v1/auth/mfa/verify',async route=>{verificationChallenge=route.request().postDataJSON().challenge_token;await route.fulfill({status:401,contentType:'application/json',body:JSON.stringify({detail:'Synthetic code refused'})});});
  await page.goto(surface==='public'?'/login.html?sterling_login=1':'/?sterling_login=1');
  await page.getByRole('button',{name:'Show password'}).click();await expect(page.getByRole('button',{name:'Hide password'})).toBeVisible();
  await page.getByLabel('Username',{exact:true}).pressSequentially('synthetic-user');await page.getByLabel('Password',{exact:true}).pressSequentially('synthetic-password');
  await page.getByRole('button',{name:surface==='public'?'Continue':'Sign in',exact:true}).click();
  await expect(page.getByRole('form',{name:'SterlingHQ authenticator verification'})).toBeVisible();
  const expiry=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('sterling.auth.pending-mfa.v1')!).expires_at);
  await page.reload();
  await expect(page.getByRole('form',{name:'SterlingHQ authenticator verification'})).toBeVisible();
  expect(passwords).toBe(1);await expect(page.getByLabel('6-digit authenticator code')).toHaveValue('');
  expect(await page.evaluate(()=>JSON.parse(sessionStorage.getItem('sterling.auth.pending-mfa.v1')!).expires_at)).toBe(expiry);
  await page.getByLabel('6-digit authenticator code').click();
  await page.getByLabel('6-digit authenticator code').pressSequentially('123456');
  await expect(page.getByText('Synthetic code refused')).toBeVisible();expect(verificationChallenge).toBe(fakeChallenge.challenge_token);
  await page.getByRole('button',{name:'Start over with username and password'}).click();
  await expect(page.getByLabel('Username',{exact:true})).toBeVisible();
  expect(await page.evaluate(()=>sessionStorage.getItem('sterling.auth.pending-mfa.v1'))).toBeNull();
  await page.reload();await expect(page.getByLabel('Username',{exact:true})).toBeVisible();
 });
 test(`${surface} expires continuation instead of silently extending verification`,async({page})=>{
  await page.addInitScript(()=>sessionStorage.setItem('sterling.auth.pending-mfa.v1',JSON.stringify({requires_totp:true,setup_required:false,challenge_token:'synthetic-expired',expires_at:1})));
  await page.goto(surface==='public'?'/login.html?sterling_login=1':'/?sterling_login=1');
  await expect(page.getByLabel('Username',{exact:true})).toBeVisible();
  expect(await page.evaluate(()=>sessionStorage.getItem('sterling.auth.pending-mfa.v1'))).toBeNull();
 });
 test(`${surface} resumes enrollment without persisting or replacing setup secrets`,async({page})=>{
  let enrollments=0;
  await page.addInitScript(()=>{if(!sessionStorage.getItem('sterling.auth.pending-mfa.v1'))sessionStorage.setItem('sterling.auth.pending-mfa.v1',JSON.stringify({requires_totp:true,setup_required:true,challenge_token:'synthetic-setup-resume',expires_at:Date.now()+60000}));});
  await page.route('**/api/v1/auth/mfa/enroll/start',route=>{enrollments++;expect(route.request().postDataJSON().challenge_token).toBe('synthetic-setup-resume');return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({secret:'TESTONLYSYNTHETIC',otpauth_uri:'otpauth://totp/Sterling:preview?secret=TESTONLYSYNTHETIC',issuer:'Sterling',account:'preview'})});});
  await page.goto(surface==='public'?'/login.html?sterling_login=1':'/?sterling_login=1');
  await expect(page.getByRole('button',{name:'Open authenticator app'})).toHaveAttribute('href',/secret=TESTONLYSYNTHETIC/);
  await page.reload();await expect(page.getByRole('button',{name:'Open authenticator app'})).toHaveAttribute('href',/secret=TESTONLYSYNTHETIC/);
  expect(enrollments).toBe(2);
  expect(await page.evaluate(()=>sessionStorage.getItem('sterling.auth.pending-mfa.v1'))).not.toContain('TESTONLYSYNTHETIC');
 });
}
