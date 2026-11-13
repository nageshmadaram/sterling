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
  await expect(page.getByRole('form',{name:'Sterling login'})).toBeVisible();
  await page.getByRole('button',{name:'Show password'}).click();
  await expect(page.getByRole('button',{name:'Hide password'})).toBeVisible();
  await page.getByLabel('Username').pressSequentially('synthetic-user');
  await page.getByLabel('Password',{exact:true}).pressSequentially('synthetic-password');
  await expect(page.getByLabel('Username')).toHaveValue('synthetic-user');
  await expect(page.getByLabel('Password',{exact:true})).toHaveValue('synthetic-password');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('form',{name:'Sterling authenticator verification'})).toBeVisible();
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
  await expect(page.getByRole('form',{name:'Sterling login'})).toBeVisible();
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
  const launch=page.locator('.signin-mobile-app-launch a');
  if(project==='android-chromium-emulated') {
    await expect(launch).toHaveAttribute('href', /package=com\.google\.android\.apps\.authenticator2/);
  } else if (project==='iphone-webkit-emulated') {
    await expect(launch).toHaveAttribute('href','otpauth://');
  } else {
    await expect(launch).toHaveCount(0);
  }
  // A previously enrolled user's seed is NEVER requested or included in launch URI.
  await expect(page.getByLabel('Authenticator setup secret')).toHaveCount(0);
});
