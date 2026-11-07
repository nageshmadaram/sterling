import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {mockGuidelinesApp} from './fixtures/guidelinesApp';

const SHA='a'.repeat(40),HEAD='b'.repeat(40);
async function openPullRequests(page: Page) {
 const navigation=page.getByRole('navigation',{name:'KITE modules'});
 const system=navigation.getByRole('button',{name:'System',exact:true});
 if(await system.getAttribute('aria-expanded')==='false')await system.click();
 await navigation.getByRole('button',{name:'Pull requests',exact:true}).click();
}
function fixture(){
 const inventory={repository:'nageshmadaram/sterling',main_sha:SHA,fetched_at:new Date().toISOString(),stale:false,
  open_count:1,draft_count:0,ci_complete:true,failed_workflows:0,in_progress_workflows:1,
  pull_requests:[{number:541,title:'Live delivery infographic',draft:false,head_sha:HEAD,updated_at:new Date().toISOString(),url:'https://github.com/nageshmadaram/sterling/pull/541',mergeable:true,mergeable_state:'clean',ci:{status:'in_progress',failed:0,in_progress:1,total:1}}]};
 return {inventory,delivery:{repository:inventory.repository,connection:{connected:true,configured:true,needs_reconnect:false,error:null},github_error:null,
  github:{inventory,recent:[{number:540,title:'Compatible frontend publication',head_sha:HEAD,merge_sha:SHA,merged_at:new Date().toISOString(),state:'merged',url:'https://github.com/nageshmadaram/sterling/pull/540'}],
   checks:{[SHA]:[{name:'Backend regression',provider:'github-actions',status:'in_progress',conclusion:null,execution:'unknown',url:'https://github.com/nageshmadaram/sterling/actions/runs/1'}]},fetched_at:new Date().toISOString(),stale:false,required_checks:[],policy_scope:'branch protection'},
  runtime:{observed_at:new Date().toISOString(),supervisor_fresh:true,target_sha:SHA,build_ready:true,update_pending:false,blocker:null,backend_sha:'c'.repeat(40),dev_mode:'published_alias',
   sites:[{id:'local',url:'http://127.0.0.1:5180',sha:SHA,verified:true},{id:'dev',url:'http://127.0.0.1:5174',sha:SHA,verified:true},{id:'cloudflare',url:'https://sample-tunnel.trycloudflare.com',sha:SHA,verified:true}]}}};
}

for(const preset of ['stellar','stellar-dark'] as const)for(const mode of ['horizontal','vertical'] as const)for(const width of [390,1440]){
 test(`${preset} ${mode} at ${width}: actual Pull Requests page with mocked evidence`,async({page},info)=>{
  await page.setViewportSize({width,height:1100});
  await mockGuidelinesApp(page,preset,false,false,true);
  const data=fixture();
  await page.route('**/api/v1/ops/delivery-view',route=>route.fulfill({json:data.delivery}));
  await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{connected:true,configured:true,can_configure:true,error:null}}));
  await page.route('**/api/v1/ops/pull-request-report',route=>route.fulfill({json:data.inventory}));
  await page.goto('/kite');
  const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
  if(await trigger.isVisible())await trigger.click();
  await openPullRequests(page);
  const flow=page.getByRole('region',{name:'Live delivery view'});
  await expect(flow.getByText('All 3 verified')).toBeVisible();
  await expect(page.getByLabel('Watchlist pane',{exact:true})).toHaveCount(0);
  if(width===1440)expect((await flow.boundingBox())!.width).toBeGreaterThan(1000);
  await flow.getByRole('button',{name:mode==='horizontal'?'↔ Horizontal':'↕ Vertical'}).click();
  await expect(flow.getByRole('list',{name:'Delivery stages'}).getByRole('listitem')).toHaveCount(7);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  const audit=await new AxeBuilder({page}).include('.delivery-view').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
  expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
  await flow.scrollIntoViewIfNeeded();
  await page.screenshot({path:info.outputPath('delivery-'+mode+'-'+width+'.png'),fullPage:false});
  expect(await flow.locator('.delivery-step.active .delivery-stage-icon').evaluate(el=>getComputedStyle(el).animationName)).toBe('delivery-pulse');
  await page.emulateMedia({reducedMotion:'reduce'});
  const animation=await flow.locator('.delivery-step.active .delivery-stage-icon').evaluate(el=>getComputedStyle(el).animationName);
  expect(animation).toBe('none');
  await flow.getByRole('combobox',{name:'Follow'}).selectOption('541');
  await expect(flow.getByText('Awaiting merge')).toBeVisible();
  await expect(flow.getByText('All 3 verified')).toHaveCount(0);
 });
}

for(const mode of ['horizontal','vertical'] as const)for(const width of [390,1440])test(`manual merge review ${mode} at ${width} uses mocked GitHub only`,async({page},info)=>{
 await page.setViewportSize({width,height:1100});
 await mockGuidelinesApp(page,'stellar-dark',false,false,true);
 const data=fixture();let submitted:unknown=null;
 await page.route('**/api/v1/ops/delivery-view',route=>route.fulfill({json:data.delivery}));
 await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{connected:true,configured:true,can_configure:true,can_merge:true,access_allowed:true}}));
 await page.route('**/api/v1/ops/pull-request-report',route=>route.fulfill({json:data.inventory}));
 await page.route('**/api/v1/ops/github-merge/541',route=>{
  if(route.request().method()==='POST'){
   submitted=route.request().postDataJSON();
   return route.fulfill({json:{status:'merged',head_sha:HEAD,merge_sha:SHA,manual_ci:true,reason:'CI billing is unavailable today'}});
  }
  return route.fulfill({json:{number:541,title:'Live delivery infographic',head_sha:HEAD,can_merge:true,blockers:[],requires_manual_ci:true,last_decision:null}});
 });
 await page.goto('/kite');
 const trigger=page.getByRole('button',{name:'Open navigation',exact:true});if(await trigger.isVisible())await trigger.click();
 await openPullRequests(page);
 const flow=page.getByRole('region',{name:'Live delivery view'});
 await flow.getByRole('button',{name:mode==='horizontal'?'↔ Horizontal':'↕ Vertical'}).click();
 await flow.getByRole('combobox',{name:'Follow'}).selectOption('541');
 const ci=flow.locator('.delivery-step').filter({has:page.getByText('CI checks',{exact:true})});
 await ci.locator('summary').click();
 await ci.getByRole('button',{name:'Review merge readiness'}).click();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 const merge=flow.getByRole('button',{name:'Merge PR #541'});await expect(merge).toBeDisabled();
 await flow.getByRole('checkbox',{name:'Continue without passing advisory CI'}).check();
 await flow.getByRole('textbox',{name:'Reason for manual continuation'}).fill('CI billing is unavailable today');
 const audit=await new AxeBuilder({page}).include('.delivery-view').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
 expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
 await merge.scrollIntoViewIfNeeded();await page.screenshot({path:info.outputPath('manual-merge-'+mode+'-'+width+'.png')});
 await merge.click();expect(submitted).toBeNull();
 await page.getByRole('button',{name:'Confirm merge',exact:true}).click();
 await expect(flow.getByText(/Merged and verified/)).toBeVisible();
 expect(submitted).toEqual({expected_head_sha:HEAD,manual_ci:true,reason:'CI billing is unavailable today'});
});

for(const width of [390,1440])test(`admin shared App setup at ${width} uses mocked access only`,async({page},info)=>{
 await page.setViewportSize({width,height:1100});await mockGuidelinesApp(page,'stellar-dark',false,false,true);
 const data=fixture();let configured=false,submitted:unknown=null;
 await page.route('**/api/v1/ops/delivery-view',route=>route.fulfill({json:data.delivery}));
 await page.route('**/api/v1/ops/pull-request-report',route=>route.fulfill({json:data.inventory}));
 await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{connected:false,configured,can_configure:true,can_merge:false,access_allowed:true}}));
 await page.route('**/api/v1/ops/github-connection/config',route=>{submitted=route.request().postDataJSON();configured=true;return route.fulfill({json:{configured:true}});});
 await page.goto('/kite');const trigger=page.getByRole('button',{name:'Open navigation',exact:true});if(await trigger.isVisible())await trigger.click();
 await openPullRequests(page);
 const flow=page.getByRole('region',{name:'Live delivery view'});
 await flow.getByRole('textbox',{name:'GitHub App client ID'}).fill('Iv1.syntheticClient');
 const audit=await new AxeBuilder({page}).include('.delivery-view').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
 expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
 await flow.getByLabel('GitHub App private-key file (.pem)').setInputFiles({name:'synthetic.pem',mimeType:'application/x-pem-file',buffer:Buffer.from('synthetic-private-key')});
 await flow.getByRole('button',{name:'Test & save shared connection'}).scrollIntoViewIfNeeded();await page.screenshot({path:info.outputPath('client-id-'+width+'.png')});
 await flow.getByRole('button',{name:'Test & save shared connection'}).click();
 expect(submitted).toEqual({client_id:'Iv1.syntheticClient',private_key:'synthetic-private-key'});
 await expect(flow.getByRole('button',{name:'Test & save shared connection'})).toBeDisabled();
 await expect(flow.getByText(/Shared GitHub connection verified and saved/)).toBeVisible();
});

for(const width of [390,1440])test(`selected-user GitHub admin tab at ${width} uses mocked users`,async({page},info)=>{
 await page.setViewportSize({width,height:1100});await mockGuidelinesApp(page,'stellar-dark',true,false,true);
 const member={id:'member',username:'Member',active:true,role:'user',primary:false,password_set:true,features:{kite:true,radio:false,tv:false},revision:1,activity:[],brokers:[],telegram:[],online:false,last_login_ms:null};
 let submitted:unknown=null;
 await page.route('**/api/v1/admin/directory',route=>route.fulfill({json:{users:[member],brokers:[],current_user_id:'guidelines'}}));
 await page.route('**/api/v1/ops/github-connections/member',route=>{
  if(route.request().method()==='PUT'){submitted=route.request().postDataJSON();return route.fulfill({json:{configured:true}});}
  return route.fulfill({json:{client_id:'',connected:false,configured:false,needs_reconnect:false}});
 });
 await page.goto('/administration');
 await page.getByRole('button',{name:/Member Offline/}).click();
 const detail=page.getByRole('region',{name:'Selected user'});
 await detail.getByRole('navigation',{name:'User management'}).getByRole('button',{name:'GitHub',exact:true}).click();
 await expect(detail.getByRole('heading',{name:'Member · GitHub viewing access'})).toBeVisible();
 await expect(page.getByRole('combobox',{name:'Assigned Sterling user'})).toHaveCount(0);
 await expect(detail.getByRole('textbox',{name:'GitHub App client ID'})).toHaveCount(0);
 await expect(detail.getByText(/No personal Client ID/)).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 const audit=await new AxeBuilder({page}).include('.directory-detail').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
 expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
 await page.screenshot({path:info.outputPath('admin-user-github-'+width+'.png')});
 expect(submitted).toBeNull();
 await expect(detail.getByRole('button',{name:'Open this user’s access settings'})).toBeVisible();
});


// PR release control extends the existing Pull Requests page. This synthetic
// browser scenario never merges, deploys, restarts a broker or calls live GitHub.
for(const width of [390,1440])test(`release control at ${width}: draft + no-runner evidence stay fail closed`,async({page})=>{
 await page.setViewportSize({width,height:1100});
 await mockGuidelinesApp(page,'stellar-dark',false,false,true);
 const data=fixture(); data.inventory.pull_requests[0].draft=true;
 data.inventory.draft_count=1;
 const observed=new Date().toISOString();
 const source=(target:'main'|'pr:541')=>({
  repository:'nageshmadaram/sterling',main_sha:SHA,
  target,head_sha:target==='main'?SHA:HEAD,fetched_at:observed,stale:false,complete:true,
  rulesets_checked:false,ruleset_requires_review:true,merge_queue_required:false,
  pr:target==='main'?null:{number:541,draft:true,state:'open',merged:false,
   mergeable:true,mergeable_state:'clean',updated_at:observed,merged_at:null,merge_sha:null},
  required_checks:['Work record'],check_runs:[],commit_statuses:[],
  workflows:[{id:42,name:'Work record',status:'completed',conclusion:'failure',created_at:observed,
   updated_at:observed,url:'https://github.com/nageshmadaram/sterling/actions/runs/42',
   jobs_complete:true,classification:'unclassified',jobs:[{
    name:'Work record',status:'completed',conclusion:'failure',runner_name:'',
    started_at:null,completed_at:null,steps:[],classification:'unclassified',
    url:'https://github.com/nageshmadaram/sterling/actions/jobs/99',
   }]}],
 });
 await page.route('**/api/v1/ops/pull-request-report',route=>route.fulfill({json:data.inventory}));
 await page.route('**/api/v1/ops/delivery-view',route=>route.fulfill({json:data.delivery}));
 await page.route('**/api/v1/ops/github-connection',route=>route.fulfill({json:{
  connected:true,configured:true,can_configure:false,can_merge:false,access_allowed:true,error:null,
 }}));
 await page.route('**/api/v1/ops/release-control*',route=>route.fulfill({
  json:source(route.request().url().includes('pr_number=541')?'pr:541':'main'),
 }));
 await page.goto('/kite');
 const trigger=page.getByRole('button',{name:'Open navigation',exact:true});
 if(await trigger.isVisible())await trigger.click();
 await openPullRequests(page);
 const control=page.getByRole('region',{name:'Release control and validation'});
 await expect(control.getByRole('heading',{name:'Release control'})).toBeVisible();
 await control.getByRole('combobox',{name:'Release control target'}).selectOption('pr:541');
 await expect(control.getByText('DRAFT · DO NOT MERGE')).toBeVisible();
 await expect(control.getByText('Draft PR must remain unmerged.')).toBeVisible();
 await expect(control.getByText('No executed steps reported for this job.',{exact:false})).not.toBeVisible();
 const ci=control.getByRole('region',{name:'Workflow and job diagnostics'});
 await ci.getByText('Work record',{exact:true}).first().click();
 await expect(ci.getByText('No executed steps reported for this job.',{exact:false})).toBeVisible();
 await expect(ci.getByText('unclassified',{exact:true}).first()).toBeVisible();
 await expect(control.getByText('Live broker authorization')).toBeVisible();
 await expect(control.getByText('Required checks / rulesets')).toBeVisible();
 await control.getByRole('checkbox',{name:'I inspected the currently resolved exact head SHA.'}).check();
 await expect(control.getByText('1 / 9 noted on this page only.',{exact:false})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 const audit=await new AxeBuilder({page}).include('.release-control').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
 expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
});
