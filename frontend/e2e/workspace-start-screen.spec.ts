import {expect, test, type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockGuidelinesApp, type GuidelineTheme} from './fixtures/guidelinesApp';
import {auditVisibleThemeContrast} from './fixtures/themeContrastAudit';
import {WORKSPACE_NAMES} from '../src/components/workspaces/workspaceCatalog';

const themes: GuidelineTheme[] = ['light','dark','europe','magic','magic-dark','stellar','stellar-dark'];
function appearance(theme: GuidelineTheme, startScreen?: 'chooser' | 'overview') {
  const base = theme === 'dark' || theme.endsWith('-dark') ? 'dark' : 'light';
  return JSON.stringify({base,preset:theme === 'light' || theme === 'dark' ? '' : theme,
    interfaceGuidelines:true,motion:'off',...(startScreen ? {startScreen} : {})});
}
async function openAppearance(page: Page) {
  await page.getByRole('button',{name:'Menu',exact:true}).click();
  const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});
  if(await profile.count()>0){
    await profile.getByRole('button',{name:'Appearance Studio'}).click();
  }else{
    const account=page.getByRole('dialog',{name:'Account and navigation'});
    await account.getByRole('button',{name:/^Appearance/}).click();
  }
  await expect(page.getByRole('group',{name:'After sign-in'})).toBeVisible();
}
async function selectStart(page: Page, name: string, value: string) {
  const saved = page.waitForResponse(response => {
    const request=response.request();
    if (!request.url().endsWith('/api/v1/auth/preferences') || request.method() !== 'PATCH') return false;
    const raw=request.postDataJSON()?.values?.sterling_appearance_v1;
    return !!raw && JSON.parse(raw).startScreen === value && response.status() === 200;
  });
  await page.getByRole('radio',{name,exact:true}).check();
  await saved;
}

test.beforeEach(async({page})=>serveStellarBuild(page));
for (const theme of themes) for (const width of [390,1440]) test(`@flow:workspace-start default chooser and account choices ${theme} ${width}`,async({page},info)=>{
  await page.setViewportSize({width,height:900});await page.emulateMedia({reducedMotion:'reduce'});
  // An existing account without the new field receives the same default as a new account.
  await mockGuidelinesApp(page,theme,false,false,true,{sterling_appearance_v1:appearance(theme)});
  await page.goto('/');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
  const dialog=page.getByRole('dialog',{name:'Choose your workspace'});
  await expect(dialog).toBeVisible();
  for (const name of [WORKSPACE_NAMES.kite,'Echo','Space']) await expect(dialog.getByRole('link',{name:`Open ${name}`,exact:true})).toBeVisible();
  await expect(dialog.locator('.st-workspace-model')).toHaveCount(0);
  await expect(dialog.getByRole('button',{name:'Close workspace selector'})).toBeFocused();
  const bounds=await dialog.boundingBox();expect(bounds!.x).toBeGreaterThanOrEqual(0);expect(bounds!.x+bounds!.width).toBeLessThanOrEqual(width+1);
  expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  const a11y=await new AxeBuilder({page}).include('.workspace-dialog').analyze();expect(a11y.violations.filter(v=>v.impact==='serious'||v.impact==='critical')).toEqual([]);
  await page.screenshot({path:info.outputPath(`${theme}-${width}-entry.png`)});
  // Native dialog traps focus and Escape reveals a useful, working overview.
  await page.keyboard.press('Shift+Tab');expect(await page.evaluate(()=>!!document.activeElement?.closest('dialog'))).toBe(true);
  await page.keyboard.press('Escape');await expect(dialog).toBeHidden();
  await expect(page.locator('.st-workspace-model')).toHaveCount(3);
  await openAppearance(page);
  const choices=page.getByRole('group',{name:'After sign-in'});
  await expect(choices).toContainText('Default');await expect(choices).toContainText('New');
  await expect(page.getByRole('radio',{name:'Workspace chooser',exact:true})).toBeChecked();
  const contrast=await page.evaluate(auditVisibleThemeContrast,'.appearance-settings');expect(contrast.violations).toEqual([]);
  await page.screenshot({path:info.outputPath(`${theme}-${width}-settings.png`)});
  await selectStart(page,'Workspace overview','overview');
  await page.reload();await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
  // Reload retains an account Settings deep link. Close it, then enter the root explicitly.
  const profile=page.getByRole('dialog',{name:'SterlingHQ profile'});
  if (await profile.isVisible()) await page.getByRole('button',{name:'Close profile',exact:true}).click();
  await page.goto('/');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
  await expect(dialog).toBeHidden();await expect(page.locator('.st-workspace-model')).toHaveCount(3);
  await openAppearance(page);await expect(page.getByRole('radio',{name:'Workspace overview',exact:true})).toBeChecked();
  await selectStart(page,'Workspace chooser','chooser');
  await page.goto('/');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});await expect(dialog).toBeVisible();
  await dialog.getByRole('link',{name:'Open Echo',exact:true}).click();await expect(page).toHaveURL(/\/radio$/);await expect(dialog).toBeHidden();
});

for (const startScreen of ['chooser','overview'] as const) test(`@flow:workspace-start actual sign-in respects restored ${startScreen}`,async({page})=>{
  await mockGuidelinesApp(page,'light',false,false,true,{sterling_appearance_v1:JSON.stringify({...JSON.parse(appearance('light',startScreen)),interfaceGuidelines:false})});
  let signedIn=false;
  await page.route('**/api/v1/auth/me',route=>route.fulfill(signedIn?{json:{user_id:'guidelines',username:'Viewer',role:'user',administrator:false,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:true},policy_revision:1}}:{status:401,json:{detail:'Sign in'}}));
  const challenge='synthetic-start-screen-challenge';
  await page.route('**/api/v1/auth/login',route=>route.fulfill({json:{challenge_token:challenge,requires_totp:true,setup_required:false}}));
  await page.route('**/api/v1/auth/mfa/verify',route=>{
    const body=route.request().postDataJSON();
    if(body.challenge_token!==challenge||body.code!=='123456')return route.fulfill({status:401,json:{detail:'Synthetic verification refused'}});
    signedIn=true;
    return route.fulfill({json:{access_token:'synthetic-access',refresh_token:'synthetic-refresh',token_type:'bearer'}});
  });
  let release!:()=>void;const hold=new Promise<void>(resolve=>{release=resolve;});
  await page.route('**/api/v1/auth/preferences',async route=>{if(route.request().method()==='GET')await hold;return route.fallback();});
  try{
    await page.goto('/?sterling_login=1');await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:15000});
    await page.getByLabel('Username',{exact:true}).fill('viewer');await page.getByLabel('Password',{exact:true}).fill('Synthetic-password-123');await page.getByRole('button',{name:'Sign in',exact:true}).click();
    await expect(page.getByRole('form',{name:'SterlingHQ authenticator verification'})).toBeVisible();
    await expect(page.getByRole('dialog',{name:'Choose your workspace'})).toBeHidden();
    await page.getByLabel('6-digit authenticator code').fill('123456');
    await expect(page.locator('html')).toHaveAttribute('data-startup','loading');
    await expect(page.getByRole('status',{name:'Loading SterlingHQ',exact:true})).toBeVisible();
    await expect(page.getByRole('dialog',{name:'Choose your workspace'})).toBeHidden();
  }finally{release();}
  if(startScreen==='chooser'){
    const dialog=page.getByRole('dialog',{name:'Choose your workspace'});await expect(dialog).toBeVisible();await expect(dialog.getByRole('button',{name:`Open ${WORKSPACE_NAMES.kite}`,exact:true})).toHaveCount(0);await dialog.getByRole('button',{name:'Open Space',exact:true}).click();await expect(page).toHaveURL(/\/tv$/);
  }else{
    await expect(page.locator('.st-workspace-model')).toHaveCount(2);await expect(page.getByRole('dialog',{name:'Choose your workspace'})).toBeHidden();
  }
});
