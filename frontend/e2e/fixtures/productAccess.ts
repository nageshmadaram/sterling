import type {Page} from '@playwright/test';
import {mockGuidelinesApp,type GuidelineTheme} from './guidelinesApp';
import {deliveryFixture} from './deliveryEvidence';
export async function mockProductAccess(page:Page,theme:GuidelineTheme,{admin=false,github=true,kite=false,capabilityError=false}={}){
 await mockGuidelinesApp(page,theme,admin);
 const features={kite,radio:true,tv:true},visibility={kite:true,radio:true,tv:true};
 const member={id:'viewer',username:'Viewer',role:'user',active:true,primary:false,features,visibility,revision:4,brokers:[],telegram:[],activity:[],online:false,account_type:'sterling_basic'};
 const sections={brokers:{visible:false,grants:[]},telegram:{visible:false,grants:[]},integrations:{visible:github,grants:[]}};
 const state={github,revision:4,writes:[] as Array<{path:string;body:any}>,reportReads:0};
 const caps=(user_id:string,administrator=false)=>({user_id,administrator,active:true,revision:state.revision,sections:{...sections,integrations:{visible:administrator||state.github,grants:[]}}});
 await page.route('**/api/v1/**',async route=>{
  const request=route.request(),path=new URL(request.url()).pathname,method=request.method();
  if(path==='/api/v1/auth/me')return route.fulfill({json:{user_id:'guidelines',username:'Viewer',administrator:admin,role:admin?'admin':'user',features,visibility,policy_revision:1}});
  if(path==='/api/v1/settings/capabilities')return capabilityError?route.fulfill({status:503,json:{detail:'Synthetic policy unavailable'}}):route.fulfill({json:caps('guidelines',admin)});
  if(path==='/api/v1/admin/directory')return route.fulfill({json:{users:[member],brokers:[],current_user_id:'guidelines'}});
  if(path==='/api/v1/admin/access-requests')return route.fulfill({json:{requests:[]}});
  if(path==='/api/v1/auth/users/viewer/features')return route.fulfill({json:{user_id:'viewer',features,visibility,revision:state.revision}});
  if(path==='/api/v1/auth/users/viewer/configuration-access'){
   if(method==='PUT'){const body=request.postDataJSON();state.writes.push({path,body});if(body.expected_revision!==state.revision)return route.fulfill({status:409,json:{detail:'Access changed; reload'}});if(body.section==='integrations')state.github=body.visible;state.revision++;}
   return route.fulfill({json:caps('viewer')});
  }
  if(path==='/api/v1/ops/github-connection')return route.fulfill({json:{connected:true,configured:true,access_allowed:state.github,can_configure:admin,can_merge:admin,managed_by_admin:true,error:null}});
  const data=deliveryFixture();
  if(path==='/api/v1/ops/pull-request-report'){state.reportReads++;return route.fulfill({json:data.inventory});}
  if(path==='/api/v1/ops/delivery-view')return route.fulfill({json:data.delivery});
  return route.fallback(); // The base fixture denies all remaining APIs; nothing reaches a broker.
 });
 return state;
}
