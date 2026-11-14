import {test,expect,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {mockStellarApp} from './fixtures/stellarFixture';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
const themes=['sterling-control','sterling-control-dark'] as const;
async function ready(page:Page){await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:20000});await expect(page.getByTestId('stellar-app-shell')).toBeVisible();}
async function nav(page:Page){const opener=page.getByRole('button',{name:'Open navigation',exact:true});if(await opener.isVisible())await opener.click();return page.getByRole('navigation',{name:'Application navigation'});}
async function fits(page:Page){const g=await page.evaluate(()=>({width:document.documentElement.scrollWidth,viewport:innerWidth}));expect(g.width).toBeLessThanOrEqual(g.viewport+1);}
test.beforeEach(async({page})=>serveStellarBuild(page));
for(const theme of themes)for(const width of [390,1440]){
 test(`${theme} ${width}: home and preserved trading metrics`,async({page},info)=>{
  await page.setViewportSize({width,height:960});await mockStellarApp(page,theme);await page.goto('/hub');await ready(page);
  await expect(page.getByRole('heading',{name:'Home',exact:true})).toBeVisible();await fits(page);
  await page.screenshot({path:info.outputPath('home.png')});
  await page.getByRole('button',{name:'Open Trading',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
  await expect(page.getByRole('region',{name:'AVAILABLE MARGIN',exact:true})).toContainText('₹2,75,640');
  await expect(page.getByLabel('System and data status')).toContainText('Live routing off');
  await fits(page);await page.screenshot({path:info.outputPath('trading.png')});
  const results=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
  expect(results.violations.filter(v=>v.impact==='critical'||v.impact==='serious')).toEqual([]);
  await (await nav(page)).getByRole('link',{name:'Positions',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Positions',exact:true}).first()).toBeVisible();await expect(page).toHaveURL(/page=positions/);
  if(width<960)await expect(page.getByRole('button',{name:'Open navigation',exact:true})).toBeFocused();
  await page.goBack();await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
 });
}
for(const theme of themes){
 test(`${theme}: every top-level tool mounts without a second navigation owner`,async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
  await mockStellarApp(page,theme);await page.goto('/kite');await ready(page);
  const delivery=page.getByRole('button',{name:'Work & Delivery',exact:true});if(await delivery.getAttribute('aria-expanded')==='false')await delivery.click();
  for(const [label,title] of [['Orders','Orders'],['Holdings','Holdings'],['PCR analytics','PCR analytics'],['Astrology','Astrology'],['Backtest','Backtest'],['Data','Data'],['Account tools','Markets'],['To-do','To-do'],['Release notes','Release notes'],['Settings','Settings'],['Help','Help']]){
   await (await nav(page)).getByRole('link',{name:label,exact:true}).click();
   await expect(page.locator('.control-page-header h1')).toHaveText(title);await fits(page);
  }
  expect(errors).toEqual([]);await expect(page.locator('.kite-activity-rail,.kite-topnav,.term-root')).toHaveCount(0);
 });
 test(`${theme}: search, theme persistence, collapsed labels and account settings`,async({page})=>{
  await mockStellarApp(page,theme);await page.goto('/kite');await ready(page);
  await page.getByRole('button',{name:'Collapse sidebar',exact:true}).click();
  await expect(page.getByRole('link',{name:'Positions',exact:true})).toHaveAttribute('title',/Positions/);
  const trigger=page.getByRole('button',{name:'Open command palette',exact:true});await trigger.focus();await page.keyboard.press('Control+k');
  const input=page.getByRole('combobox',{name:'Search Sterling'});await expect(input).toBeFocused();await input.fill('backtest');await page.keyboard.press('Enter');
  await expect(page.locator('.control-page-header h1')).toHaveText('Backtest');await expect(page.getByRole('tab',{name:'Historical runs',exact:true})).toBeVisible();
  const target=theme==='sterling-control'?'Dark':'Light';await page.getByRole('button',{name:`Switch to Sterling Control ${target}`,exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-appearance',theme==='sterling-control'?'sterling-control-dark':'sterling-control');
  await page.reload();await ready(page);await expect(page.locator('html')).toHaveAttribute('data-appearance',theme==='sterling-control'?'sterling-control-dark':'sterling-control');
  await page.getByRole('button',{name:'Menu',exact:true}).click();await page.getByRole('button',{name:'Security & sessions',exact:true}).click();
  await expect(page.getByRole('dialog',{name:/Profile|Account/i}).first()).toBeVisible();
 });
 test(`${theme}: denied direct routes never mount protected owners`,async({page})=>{
  await mockStellarApp(page,theme);await page.route('**/api/v1/auth/me',route=>route.fulfill({json:{user_id:'guidelines',username:'Limited',role:'user',administrator:false,features:{kite:false,radio:true,tv:false},visibility:{kite:false,radio:true,tv:false},policy_revision:2}}));
  await page.goto('/kite?page=orders');await ready(page);await expect(page.getByRole('heading',{name:'Workspace unavailable'})).toBeVisible();
  await expect(page.locator('.st-kite')).toHaveCount(0);await expect((await nav(page)).getByRole('link',{name:'Orders',exact:true})).toHaveCount(0);
  await page.goto('/administration');await ready(page);await expect(page.getByRole('heading',{name:'Administrator access required'})).toBeVisible();await expect(page.locator('.admin-directory')).toHaveCount(0);
 });
 test(`${theme}: sign-in is themed before session verification`,async({page},info)=>{
  await page.setViewportSize({width:390,height:844});await mockGuidelinesApp(page,theme,false,true);await page.goto('/?sterling_login=1');
  await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();await expect(page.locator('html')).toHaveAttribute('data-appearance',theme);
  await fits(page);await page.screenshot({path:info.outputPath('sign-in.png')});
 });
}
for(const scenario of ['empty','partial','offline','failed'] as const)test(`Control ${scenario}: preserves uncertainty and recovery`,async({page})=>{
 await mockStellarApp(page,'sterling-control-dark',scenario);await page.goto('/kite');await ready(page);await expect(page.getByLabel('System and data status')).toContainText('Live routing off');await fits(page);
 if(scenario==='empty')await expect(page.getByText('No holdings returned')).toBeVisible();
 if(scenario==='offline')await expect(page.getByText(/Connect your broker|Broker disconnected|Connect broker/i).first()).toBeVisible();
});
for(const theme of themes)for(const width of [320,768,1440])test(`${theme} ${width}: administration, scoped templates and draft protection`,async({page},info)=>{
 await page.setViewportSize({width,height:1000});await page.emulateMedia({reducedMotion:'reduce'});await mockStellarApp(page,theme,'verified',true);
 const member={id:'review-member',username:'Media member',role:'user',active:true,password_set:true,primary:false,photo:'',account_type:'sterling_basic',features:{kite:false,radio:true,tv:true},revision:1,online:false,last_login_ms:null,activity:[],brokers:[],telegram:[]};
 const writes:string[]=[];
 await page.route('**/api/v1/**',async route=>{
  const p=new URL(route.request().url()).pathname;
  if(p==='/api/v1/admin/directory')return route.fulfill({json:{users:[member],brokers:[],current_user_id:'guidelines'}});
  if(p==='/api/v1/auth/users'){if(route.request().method()!=='GET')writes.push(p);return route.fulfill({json:{users:[member],current_user_id:'guidelines'}});}
  return route.fallback();
 });
 await page.goto('/administration');await ready(page);await expect(page.getByRole('heading',{name:'People & access',exact:true})).toBeVisible();await fits(page);
 await page.getByRole('button',{name:'Add user',exact:true}).click();const form=page.getByRole('form',{name:'Create Sterling user'});await expect(form).toBeVisible();
 await form.getByRole('button',{name:/Sterling Pro\+ .*Apply template/}).click();await expect(form.getByRole('checkbox',{name:'Allow kite access'})).toBeChecked();
 const tiers=page.getByRole('region',{name:'Observed Sterling account tiers'});await tiers.getByRole('button',{name:'1 Sterling Basic',exact:true}).click();
 const confirmation=page.getByRole('alertdialog',{name:'Discard unsaved changes?'});await expect(confirmation).toBeVisible();await confirmation.getByRole('button',{name:'Cancel',exact:true}).click();await expect(form).toBeVisible();
 await fits(page);expect(writes).toEqual([]);await page.screenshot({path:info.outputPath('administration-draft.png')});
});
for(const theme of themes)test(`${theme}: profile draft survives repeated mobile Back`,async({page})=>{
 await page.setViewportSize({width:390,height:844});await mockStellarApp(page,theme);await page.goto('/hub?account=profile');await ready(page);
 await expect(page.getByLabel('Profile display name')).toBeVisible();await page.getByLabel('Profile display name').fill('Keep this review draft');
 await page.goBack();await expect(page.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
 await page.goBack();await expect(page.getByLabel('Profile display name')).toHaveValue('Keep this review draft');
 await page.goBack();await expect(page.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();await page.getByRole('button',{name:'Discard and close'}).click();await expect(page.getByRole('dialog')).toHaveCount(0);
});
for(const theme of themes)test(`${theme}: canonical research aliases preserve selected tool on reload`,async({page})=>{
 await mockStellarApp(page,theme);await page.goto('/kite?page=more&tab=data');await ready(page);
 await expect(page.locator('.control-page-header h1')).toHaveText('Data');await expect(page.getByRole('tab',{name:'Market data',exact:true})).toHaveAttribute('aria-selected','true');await expect(page).toHaveURL(/page=data/);
 await page.reload();await ready(page);await expect(page.getByRole('tab',{name:'Market data',exact:true})).toHaveAttribute('aria-selected','true');
 await page.goto('/kite?page=more&tab=backtest');await ready(page);await expect(page.locator('.control-page-header h1')).toHaveText('Backtest');await expect(page.getByRole('tab',{name:'Historical runs',exact:true})).toHaveAttribute('aria-selected','true');
});
