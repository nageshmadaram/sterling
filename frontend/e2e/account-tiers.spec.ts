import {expect,test} from '@playwright/test';
import {serveStellarBuild} from './fixtures/serveStellarBuild';
import {mockStellarApp} from './fixtures/stellarFixture';

for(const theme of ['stellar','stellar-dark'] as const) for(const width of [320,390,768,1440]) {
 test(`Account tiers ${theme} ${width}px: templates, filters, draft guard and reduced motion`,async({page},info)=>{
  await page.setViewportSize({width,height:1000});
  await page.emulateMedia({reducedMotion:'reduce'});
  await serveStellarBuild(page);
  await mockStellarApp(page,theme,'verified',true);
  const features={kite:false,radio:true,tv:true};
  const member={id:'synthetic-member',username:'Media member',role:'user',active:true,password_set:true,primary:false,photo:'',account_type:'sterling_basic',features,revision:1,online:false,last_login_ms:null,activity:[],brokers:[],telegram:[]};
  const writes:string[]=[];
  await page.route('**/api/v1/**',async route=>{
   const request=route.request(),path=new URL(request.url()).pathname;
   if(path==='/api/v1/admin/directory')return route.fulfill({json:{users:[member],brokers:[],current_user_id:'guidelines'}});
   if(path==='/api/v1/auth/users'){
    if(request.method()!=='GET')writes.push(path);
    return route.fulfill({json:{users:[member],current_user_id:'guidelines'}});
   }
   return route.fallback();
  });
  await page.goto('/administration');
  await expect(page.getByRole('heading',{name:'Administration',exact:true})).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready');
  await expect(page.locator('#sterling-startup')).toBeHidden();
  async function expectModelVisible(){
  const modelBounds=await page.locator('.admin-account-hero').evaluate(hero=>{
   const heroBox=hero.getBoundingClientRect(),model=hero.querySelector('.admin-account-model')!.getBoundingClientRect();
   const clip={top:Math.max(heroBox.top,model.top),bottom:Math.min(heroBox.bottom,model.bottom),left:Math.max(heroBox.left,model.left),right:Math.min(heroBox.right,model.right)};
   return [...hero.querySelectorAll('.admin-model-slab,.admin-model-core')].map(node=>{
    const rect=node.getBoundingClientRect();return {layer:node.textContent,inside:rect.top>=clip.top&&rect.bottom<=clip.bottom&&rect.left>=clip.left&&rect.right<=clip.right};
   });
  });
  expect(modelBounds.every(layer=>layer.inside),JSON.stringify(modelBounds)).toBe(true);
  }
  await expectModelVisible();
  const toggle=page.getByRole('button',{name:'Explore access layers'});
  await toggle.focus();await page.keyboard.press('Enter');
  await expect(page.getByRole('button',{name:'Collapse layers'})).toHaveAttribute('aria-pressed','true');
  expect(await page.locator('.admin-model-stage').evaluate(el=>getComputedStyle(el).transitionDuration)).toBe('0s');
  await expectModelVisible();
  const tiers=page.getByRole('region',{name:'Observed Sterling account tiers'});
  await tiers.getByRole('button',{name:'1 Sterling Basic',exact:true}).click();
  await expect(tiers.getByRole('button',{name:'1 Sterling Basic',exact:true})).toHaveAttribute('aria-pressed','true');
  await expect(page.getByRole('combobox',{name:'Account tier'})).toHaveValue('Sterling Basic');
  await page.getByRole('button',{name:'Add user',exact:true}).click();
  const form=page.getByRole('form',{name:'Create Sterling user'});
  await expect(form).toBeVisible();
  for(const tier of ['Basic','Pro','Pro+']){
   await form.getByRole('button',{name:new RegExp(`Sterling ${tier.replace('+','\\+')} .*Apply template`)}).click();
   await expect(form.getByRole('checkbox',{name:'Allow kite access'})).toBeChecked({checked:tier!=='Basic'});
   await expect(form.getByRole('checkbox',{name:'Allow radio access'})).toBeChecked();
   await expect(form.getByRole('checkbox',{name:'Allow tv access'})).toBeChecked();
   await expect(form.getByRole('checkbox',{name:'Broker settings',exact:true})).toBeChecked({checked:tier==='Pro+'});
  }
  // A tier shortcut must not silently unmount this unsaved account form.
  await tiers.getByRole('button',{name:'1 Sterling Basic',exact:true}).click();
  const confirm=page.getByRole('alertdialog',{name:'Discard unsaved changes?'});
  await expect(confirm).toBeVisible();await confirm.getByRole('button',{name:'Cancel',exact:true}).click();
  await expect(form).toBeVisible();
  const geometry=await page.locator('.administration').evaluate(el=>({client:el.clientWidth,scroll:el.scrollWidth,offenders:[...el.querySelectorAll('*')].map(node=>({tag:node.tagName,cls:node.className,right:node.getBoundingClientRect().right,width:node.getBoundingClientRect().width})).filter(node=>node.right>el.getBoundingClientRect().right+1)}));
  expect(geometry.scroll,JSON.stringify(geometry)).toBeLessThanOrEqual(geometry.client+1);
  expect(writes).toEqual([]);
  const screenshot=info.outputPath('account-tier-onboarding.png');
  await page.screenshot({path:screenshot,fullPage:true});
  await info.attach('account-tier-onboarding',{path:screenshot,contentType:'image/png'});
 });
}
