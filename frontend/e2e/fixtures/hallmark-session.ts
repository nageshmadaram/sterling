import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import type {Page} from '@playwright/test';

/** Real app and player documents with isolated, deterministic service responses. */
export async function hallmarkSession(page:Page, admin=false) {
  if(page.context().browser()?.browserType().name()==='chromium')await page.context().grantPermissions(['local-network-access']);
  await page.route('**/*',route=>{
    const host=new URL(route.request().url()).hostname;
    return ['localhost','127.0.0.1'].includes(host)?route.continue():route.abort();
  });
  await page.addInitScript(()=>{if(window!==window.top)return;sessionStorage.setItem('sterling.auth.access','theme-fixture');sessionStorage.setItem('sterling.auth.refresh','theme-fixture-refresh');});
  let preferences:Record<string,string>={};
  await page.route('**/api/v1/**',async route=>{
    const request=route.request(),path=new URL(request.url()).pathname;
    if(path==='/api/v1/auth/preferences') {
      if(request.method()==='PATCH')preferences={...preferences,...request.postDataJSON()?.values};
      return route.fulfill({json:{initialized:true,values:preferences}});
    }
    if(/\/media\/(tv|radio)\/access$/.test(path))return route.fulfill({json:{document_url:path.replace('access','document')}});
    const media=path.match(/\/media\/(tv|radio)\/document$/);
    if(media)return route.fulfill({contentType:'text/html',body:readFileSync(resolve(import.meta.dirname,`../../../backend/app/media_templates/${media[1]}.html`),'utf8')});
    const data=path==='/api/v1/auth/me'?{user_id:'theme-qa',username:'Theme QA',role:admin?'admin':'user',administrator:admin,features:{kite:true,radio:true,tv:true},policy_revision:1}
      :path==='/api/v1/auth/profile'?{username:'Theme QA',display_name:'Theme QA'}
      :path==='/api/v1/settings/capabilities'?{user_id:'theme-qa',revision:1,administrator:admin,active:true,sections:{brokers:{visible:admin,grants:[]},telegram:{visible:admin,grants:[]},integrations:{visible:admin,grants:[]}}}
      :path==='/api/v1/admin/directory'?{users:[],brokers:[],current_user_id:'theme-qa'}
      :path==='/api/v1/admin/access-requests'?{requests:[]}
      :path==='/api/v1/kite/accounts'?{accounts:[],active_account_id:null}
      :path==='/api/v1/kite/telegram/targets'?{targets:[]}:null;
    return data?route.fulfill({json:data}):route.fulfill({status:503,json:{detail:'No live service in theme fixture'}});
  });
  await page.routeWebSocket('**/api/v1/stream/ws**',socket=>socket.onMessage(message=>{
    try {if(JSON.parse(String(message)).action==='auth')socket.send(JSON.stringify({type:'auth_ok',user_id:'theme-qa'}));} catch { /* unrelated frame */ }
  }));
}
