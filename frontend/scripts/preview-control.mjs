/** Isolated review server. No proxy, broker connection, real credential or production import. */
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve,extname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isPreferenceKey} from '../src/appearance/preferenceKeys.ts';
import {stellarFixtureData} from '../e2e/fixtures/stellarData.ts';
const root=resolve(fileURLToPath(new URL('../dist',import.meta.url)));
const port=Number(process.env.CONTROL_REVIEW_PORT||5186);
const preferences={sterling_theme:'light',sterling_theme_default_migrated_v1:'true',sterling_auto_fit_density:'false',sterling_appearance_v1:JSON.stringify({interfaceGuidelines:true,base:'light',preset:'sterling-control',font:'preset',motion:'system',background:'plain',corners:'preset',accent:'',favorites:[]})};
const policy={user_id:'control-review',username:'Review account',role:'admin',administrator:true,features:{kite:true,radio:true,tv:true},policy_revision:1};
const types={'.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.html':'text/html','.json':'application/json'};
const server=createServer(async(req,res)=>{
 const url=new URL(req.url||'/',`http://localhost:${port}`);
 const json=(status,body)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(body));};
 if(url.pathname.startsWith('/api/')){
  if(req.method==='PATCH'&&url.pathname==='/api/v1/auth/preferences'){
   let body='';for await(const chunk of req){body+=chunk;if(body.length>200000)return json(413,{detail:'Preview request too large'});}
   try{const values=JSON.parse(body).values||{};for(const [key,value] of Object.entries(values)){if(isPreferenceKey(key)&&(typeof value==='string'||value===null)){if(value===null)delete preferences[key];else preferences[key]=value;}}return json(200,{initialized:true,values:preferences});}catch{return json(400,{detail:'Invalid preview preference'});}
  }
  if(!['GET','HEAD'].includes(req.method||''))return json(423,{detail:'Isolated review: all business mutations are disabled. No live services are connected.'});
  const p=url.pathname;
  if(p==='/api/v1/auth/me')return json(200,policy);
  if(p==='/api/v1/auth/preferences')return json(200,{initialized:true,values:preferences});
  if(p==='/api/v1/auth/profile')return json(200,{username:policy.username,display_name:policy.username});
  if(p==='/api/v1/settings/capabilities')return json(200,{user_id:policy.user_id,revision:1,administrator:true,active:true,sections:{brokers:{visible:true,grants:[]},telegram:{visible:true,grants:[]},integrations:{visible:true,grants:[]}}});
  if(p==='/api/v1/admin/directory')return json(200,{users:[],brokers:[],current_user_id:policy.user_id});
  if(p==='/api/v1/admin/access-requests')return json(200,{requests:[]});
  if(p==='/api/v1/kite/accounts')return json(200,{accounts:[],active_account_id:null});
  const fixture=stellarFixtureData(p,url.searchParams.get('review-state')||'verified');
  if(fixture)return json(fixture.status||200,fixture.json);
  return json(503,{detail:'This service is unavailable in the isolated review. No real service is connected.'});
 }
 const relative=extname(url.pathname)?decodeURIComponent(url.pathname).replace(/^\//,''):'index.html';
 const filename=resolve(root,relative);
 if(!filename.startsWith(root+'/')){res.writeHead(400);return res.end();}
 try{
  let body=await readFile(filename);
  if(relative==='index.html'){
   const bootstrap=`<script>sessionStorage.setItem('sterling.auth.access','isolated-review-only');if(!localStorage.getItem('sterling_appearance_v1'))localStorage.setItem('sterling_appearance_v1',${JSON.stringify(preferences.sterling_appearance_v1)});</script>`;
   const notice='<div role="note" style="position:fixed;bottom:8px;right:8px;z-index:2147483647;border:1px solid #7b8796;border-radius:4px;background:#fff;color:#18202b;padding:6px 10px;font:12px/16px system-ui;max-width:calc(100vw - 16px)">Isolated review · Synthetic records · Business actions disabled</div>';
   body=Buffer.from(body.toString().replace('<head>','<head>'+bootstrap).replace('</body>',notice+'</body>'));
  }
  res.writeHead(200,{'Content-Type':types[extname(filename)]||'application/octet-stream','Cache-Control':'no-store','X-Sterling-Review':'synthetic-read-only'});res.end(body);
 }catch{res.writeHead(404);res.end('Build the frontend before starting the Control review server.');}
});
server.listen(port,'127.0.0.1',()=>console.log(`Sterling Control isolated review: http://localhost:${port}/hub — synthetic records; no live services.`));
