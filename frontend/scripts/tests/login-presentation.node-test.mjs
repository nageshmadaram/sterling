/** Public login regression checks with synthetic data; no browser or live backend. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const require=createRequire(new URL('../../package.json',import.meta.url));
const {JSDOM}=require('jsdom');
const html=readFileSync(new URL('../../public/login.html',import.meta.url),'utf8');
function fixture({appearance,theme,clipboard='123456',setup=false,verifyResponse,continuation,url='https://sterling.example/login?sterling_login=1',refresh,refreshResponse}={}) {
 const calls=[];
 const dom=new JSDOM(html,{url,runScripts:'outside-only'});
 const w=dom.window;
 if(refresh)w.sessionStorage.setItem('sterling.auth.refresh',refresh);
 if(continuation)w.sessionStorage.setItem('sterling.auth.pending-mfa.v1',JSON.stringify(continuation));
 if(appearance)w.localStorage.setItem('sterling_appearance_v1',JSON.stringify(appearance));
 if(theme)w.localStorage.setItem('sterling_theme',theme);
 Object.defineProperty(w.navigator,'userAgent',{value:'Android'});
 Object.defineProperty(w.navigator,'clipboard',{value:{readText:async()=>clipboard,writeText:async()=>{}}});
 w.fetch=async(url,options)=>{calls.push({url,payload:options?.body});if(refreshResponse&&url.endsWith('/auth/refresh'))return refreshResponse();if(verifyResponse&&url.endsWith('/mfa/verify'))return verifyResponse();return {ok:true,json:async()=>url.endsWith('/auth/login')?{requires_totp:true,setup_required:setup,challenge_token:'synthetic-challenge'}:url.endsWith('/enroll/start')?{secret:'TESTONLY',otpauth_uri:'otpauth://totp/Sterling:test?secret=TESTONLY'}:{}};};
 w.HTMLFormElement.prototype.requestSubmit=function(){this.dispatchEvent(new w.Event('submit',{cancelable:true}));};
 w.AbortController=AbortController;
 for(const script of w.document.querySelectorAll('script:not([src])'))w.eval(script.textContent);
 return {w,d:w.document,calls,close:()=>w.close()};
}
const tick=()=>new Promise(r=>setTimeout(r,0));
async function signIn(f){f.d.querySelector('#username').value='test-user';f.d.querySelector('#password').value='test-password';f.d.querySelector('#password-form').dispatchEvent(new f.w.Event('submit',{cancelable:true}));await tick();}
test('public login restores saved light/dark, preset and validated custom accent',()=>{
 for(const config of [{theme:'dark',bg:'#111318',accent:'#ff5722'}, {theme:'light',bg:'#F5F6F8',accent:'#ff5722'}, {appearance:{base:'dark',preset:''},bg:'#0f1115'}, {appearance:{base:'dark',preset:'magic-dark'},bg:'#0e0b1a',accent:'#ff5722'}, {appearance:{base:'light',preset:'magic',accent:'#123456'},bg:'#f6f3fc',accent:'#123456'}]){
  const f=fixture(config);try{assert.equal(f.d.documentElement.style.getPropertyValue('--login-bg'),config.bg);if(config.accent)assert.equal(f.d.documentElement.style.getPropertyValue('--login-accent'),config.accent);}finally{f.close();}
 }
});
test('public login primary actions use the Home warm palette in both themes and custom accents',()=>{
 const lum=hex=>{
  const c=hex.slice(1).match(/../g).map(v=>{const n=parseInt(v,16)/255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4;});
  return c[0]*.2126+c[1]*.7152+c[2]*.0722;
 };
 const contrast=(a,b)=>{const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);};
 for(const config of [{theme:'light',bg:'#fff5f0',ink:'#b94714'},{theme:'dark',bg:'#241a14',ink:'#ffb399'},{appearance:{base:'light',accent:'#ffffff'}},{appearance:{base:'dark',accent:'#000000'}}]){
  const f=fixture(config);
  try{
   const action=name=>f.d.documentElement.style.getPropertyValue('--login-action-'+name);
   if(config.bg)assert.equal(action('bg'),config.bg);
   if(config.ink)assert.equal(action('ink'),config.ink);
   for(const state of ['bg','hover','pressed'])assert.ok(contrast(action('ink'),action(state))>=4.5,state);
   for(const name of ['Continue','Verify','I saved my recovery codes — Continue'])
    assert.ok([...f.d.querySelectorAll('button.primary')].some(b=>b.textContent===name),name);
   assert.ok(f.d.querySelector('#setup-link').matches('.icon-toolbar a'));
   assert.ok(f.d.querySelector('#open-existing').matches('.icon-toolbar a'));
  }finally{f.close();}
 }
 assert.ok(html.includes('button.primary:disabled{opacity:1'));
 assert.ok(html.includes('button.primary:hover:not(:disabled)'));
});
test('public login keeps inline accessible paste icon, mobile opener and explicit verification methods',async()=>{
 const f=fixture();try{
  await signIn(f);
  const paste=f.d.querySelector('#paste-code');assert.equal(paste.getAttribute('aria-label'),'Paste verification code');assert.ok(paste.querySelector('svg'));
  assert.equal(paste.parentElement,f.d.querySelector('#code').parentElement);
  assert.equal(f.d.querySelector('#open-existing').hidden,false);assert.equal(f.d.querySelector('#open-existing').href,'otpauth://');
  f.d.querySelector('#recovery-toggle').click();assert.equal(f.d.querySelector('#recovery-toggle').getAttribute('aria-pressed'),'true');assert.equal(f.d.querySelector('#code').maxLength,24);assert.equal(f.d.querySelector('#code').autocomplete,'off');
  f.d.querySelector('#authenticator-method').click();assert.equal(f.d.querySelector('#code').maxLength,6);assert.equal(f.d.querySelector('#code').autocomplete,'one-time-code');assert.equal(f.d.querySelector('#authenticator-method').getAttribute('aria-pressed'),'true');
 }finally{f.close();}
});
test('clipboard is read only on click, valid pasted OTP schedules verification and recovery paste does not',async()=>{
 const f=fixture();try{
  await signIn(f);assert.equal(f.d.querySelector('#code').value,'');f.d.querySelector('#paste-code').click();await tick();assert.equal(f.d.querySelector('#code').value,'123456');
  await new Promise(r=>setTimeout(r,320));assert.equal(f.calls.filter(c=>c.url.endsWith('/mfa/verify')).length,1);
  f.d.querySelector('#recovery-toggle').click();await new Promise(r=>setTimeout(r,300));assert.equal(f.calls.filter(c=>c.url.endsWith('/mfa/verify')).length,1);
 }finally{f.close();}
});
test('enrollment hides recovery methods and start-over clears setup data',async()=>{
 const f=fixture({setup:true});try{await signIn(f);assert.equal(f.d.querySelector('#verification-method').hidden,true);assert.equal(f.d.querySelector('#setup-key').value,'TESTONLY');f.d.querySelector('#start-over').click();await tick();assert.equal(f.d.querySelector('#setup-key').value,'');assert.equal(f.d.querySelector('#setup-link').getAttribute('href'),null);assert.equal(f.d.querySelector('#password-form').hidden,false);}finally{f.close();}
});


test('compact two-step flow has one primary action and retains explicit recovery',async()=>{
 const f=fixture();try{
  assert.equal(f.d.querySelector('#password-form button.primary').textContent,'Continue');
  assert.equal(f.d.querySelectorAll('#password-form button.primary').length,1);
  assert.equal(f.d.querySelector('#heading').textContent,'Sign in');
  await signIn(f);
  assert.equal(f.d.querySelector('#heading').textContent,'Enter your code');
  assert.equal(f.d.querySelector('#step-caption').hidden,true);
  assert.equal(f.d.querySelector('#authenticator-method').hidden,true);
  assert.equal(f.d.querySelector('#recovery-toggle').hidden,false);
  assert.equal(f.d.querySelector('#mfa-form button.primary').textContent,'Verify');
  assert.equal(f.d.querySelector('#mfa-help').hidden,true);
  f.d.querySelector('#recovery-toggle').click();
  assert.equal(f.d.querySelector('#authenticator-method').hidden,false);
  assert.equal(f.d.querySelector('#recovery-toggle').hidden,true);
  assert.equal(f.d.querySelector('#code').maxLength,24);
  f.d.querySelector('#authenticator-method').click();
  assert.equal(f.d.querySelector('#code').maxLength,6);
  assert.equal(f.d.querySelector('#authenticator-method').hidden,true);
  f.d.querySelector('#start-over').click();
  await tick();
  assert.equal(f.d.querySelector('#password-form').hidden,false);
  assert.equal(f.d.querySelector('#mfa-form').hidden,true);
 }finally{f.close();}
});

test('sign-in removes repeated captions and MFA utilities share one icon row',async()=>{
 const f=fixture();try{
  assert.equal(f.d.querySelector('#explanation').hidden,true);
  assert.equal(f.d.querySelector('#step-caption').hidden,true);
  assert.equal(f.d.querySelector('.brand img'),null);
  assert.equal(f.d.querySelector('.brand').textContent,'SterlingHQ');
  assert.equal(f.d.querySelector('.signin-footnote'),null);
  await signIn(f);
  for(const id of ['open-existing','recovery-toggle','help-toggle','start-over']){
   const el=f.d.getElementById(id);
   assert.ok(el.closest('#signin-options'),id);
   assert.ok(el.querySelector('svg'),id);
   assert.ok(el.getAttribute('aria-label'),id);
   assert.ok(el.querySelector('span').textContent.trim(),id);
  }
  f.d.querySelector('#help-toggle').click();
  assert.equal(f.d.querySelector('#mfa-help').hidden,false);
  assert.equal(f.d.querySelector('#help-toggle').getAttribute('aria-expanded'),'true');
  f.d.querySelector('#start-over').click();await tick();
  assert.equal(f.d.querySelector('#signin-options').hidden,true);
  assert.equal(f.d.querySelector('#mfa-help').hidden,true);
 }finally{f.close();}
});
test('enrollment uses provided standard URI without a vendor package',async()=>{
 const f=fixture({setup:true});try{
  await signIn(f);
  assert.equal(f.d.querySelector('#setup-link').href,'otpauth://totp/Sterling:test?secret=TESTONLY');
  assert.equal(f.d.querySelector('#open-existing').hidden,true);
  assert.equal(f.d.querySelector('#setup-link').textContent.trim(),'Open app');
  assert.ok(!html.includes('com.google.android.apps.authenticator2'));
 }finally{f.close();}
});

test('Verify disables as soon as six digits are pasted and stays disabled until rejection',async()=>{
 let rejectRequest;
 const response=new Promise(resolve=>{rejectRequest=()=>resolve({ok:false,status:401,json:async()=>({detail:'Synthetic rejection'})});});
 const f=fixture({verifyResponse:()=>response});try{
  await signIn(f);const button=f.d.querySelector('#mfa-form button.primary');
  f.d.querySelector('#paste-code').click();await tick();
  assert.equal(button.disabled,true);assert.equal(button.textContent,'Verifying…');
  assert.equal(f.d.querySelector('#mfa-form').getAttribute('aria-busy'),'true');
  assert.equal(f.calls.filter(c=>c.url.endsWith('/mfa/verify')).length,0);
  await new Promise(r=>setTimeout(r,320));assert.equal(button.disabled,true);
  button.click();assert.equal(f.calls.filter(c=>c.url.endsWith('/mfa/verify')).length,1);
  rejectRequest();await tick();assert.equal(button.disabled,false);assert.equal(button.textContent,'Verify');
  assert.equal(f.d.querySelector('#status').textContent,'Synthetic rejection');
 }finally{f.close();}
});

const pendingKey='sterling.auth.pending-mfa.v1';
test('a recreated public page resumes MFA without password or code storage and preserves expiry',async()=>{
 const f=fixture();let saved;try{f.d.querySelector('#remember').checked=true;await signIn(f);saved=JSON.parse(f.w.sessionStorage.getItem(pendingKey));
 assert.deepEqual(Object.keys(saved).sort(),['challenge_token','expires_at','remember','requires_totp','setup_required']);
 assert.equal(saved.remember,true);assert.equal(f.w.localStorage.getItem(pendingKey),null);
 }finally{f.close();}
 const restored=fixture({continuation:saved});try{await tick();assert.equal(restored.d.querySelector('#mfa-form').hidden,false);assert.equal(restored.d.querySelector('#password-form').hidden,true);assert.equal(restored.d.querySelector('#code').value,'');assert.equal(restored.d.querySelector('#password').value,'');assert.equal(restored.d.querySelector('#remember').checked,true);assert.equal(restored.calls.filter(x=>x.url.endsWith('/auth/login')).length,0);assert.equal(JSON.parse(restored.w.sessionStorage.getItem(pendingKey)).expires_at,saved.expires_at);
 restored.d.querySelector('#start-over').click();await tick();assert.equal(restored.w.sessionStorage.getItem(pendingKey),null);
 }finally{restored.close();}
});
test('expired public continuation starts at password; enrollment re-fetches the same server setup',async()=>{
 const expired=fixture({continuation:{requires_totp:true,setup_required:false,challenge_token:'synthetic',expires_at:Date.now()-1}});
 try{assert.equal(expired.d.querySelector('#password-form').hidden,false);assert.equal(expired.w.sessionStorage.getItem(pendingKey),null);}finally{expired.close();}
 const setup=fixture({continuation:{requires_totp:true,setup_required:true,challenge_token:'synthetic-setup',expires_at:Date.now()+60000}});
 try{await tick();assert.equal(setup.d.querySelector('#setup-key').value,'TESTONLY');assert.equal(setup.calls.filter(x=>x.url.endsWith('/enroll/start')).length,1);assert.equal(setup.w.sessionStorage.getItem(pendingKey).includes('TESTONLY'),false);}finally{setup.close();}
});

test('server-rejected expired public challenge clears continuation and returns to password entry',async()=>{
 const f=fixture({verifyResponse:async()=>({ok:false,status:401,json:async()=>({detail:'Invalid or expired authentication challenge'})})});
 try{await signIn(f);f.d.querySelector('#code').value='123456';f.d.querySelector('#mfa-form').requestSubmit();await tick();await tick();assert.equal(f.d.querySelector('#password-form').hidden,false);assert.equal(f.w.sessionStorage.getItem(pendingKey),null);}finally{f.close();}
});

test('saved session shows only a neutral restoration screen during delayed successful refresh',async()=>{
 let complete;const response=new Promise(resolve=>{complete=resolve;});
 const f=fixture({url:'https://sterling.example/login',refresh:'synthetic-refresh',refreshResponse:()=>response});
 try{assert.equal(f.d.title,'Opening SterlingHQ');assert.equal(f.d.documentElement.dataset.sessionRestore,'pending');assert.equal(f.d.querySelector('#signin-content').hidden,true);assert.equal(f.d.querySelector('#restore-session').hidden,false);assert.equal(f.d.querySelector('#restore-actions').hidden,true);
 complete({ok:true,json:async()=>({access_token:'synthetic-access',refresh_token:'synthetic-next'})});await tick();
 assert.equal(f.d.querySelector('#signin-content').hidden,true);assert.equal(f.w.sessionStorage.getItem('sterling.auth.access'),'synthetic-access');
 }finally{f.close();}
});
test('only confirmed expired refresh reveals password entry and clears rejected tokens',async()=>{
 let complete;const response=new Promise(resolve=>{complete=resolve;});
 const f=fixture({url:'https://sterling.example/login',refresh:'synthetic-refresh',refreshResponse:()=>response});
 try{assert.equal(f.d.querySelector('#signin-content').hidden,true);complete({ok:false,status:401,json:async()=>({detail:'Expired session'})});await tick();
 assert.equal(f.d.querySelector('#signin-content').hidden,false);assert.equal(f.d.querySelector('#password-form').hidden,false);assert.equal(f.d.querySelector('#restore-session').hidden,true);assert.equal(f.w.sessionStorage.getItem('sterling.auth.refresh'),null);
 }finally{f.close();}
});
test('temporary refresh failure retains neutral screen and credentials, Retry is deduplicated',async()=>{
 let complete;let count=0;const response=new Promise(resolve=>{complete=resolve;});
 const f=fixture({url:'https://sterling.example/login',refresh:'synthetic-refresh',refreshResponse:()=>{count++;return count===1?Promise.resolve({ok:false,status:503,json:async()=>({detail:'Unavailable'})}):response;}});
 try{await tick();assert.equal(f.d.querySelector('#signin-content').hidden,true);assert.equal(f.d.querySelector('#restore-actions').hidden,false);assert.equal(f.w.sessionStorage.getItem('sterling.auth.refresh'),'synthetic-refresh');
 f.d.querySelector('#retry-session').click();f.d.querySelector('#retry-session').click();assert.equal(count,2);
 complete({ok:false,status:401,json:async()=>({detail:'Expired'})});await tick();assert.equal(f.d.querySelector('#password-form').hidden,false);assert.equal(f.d.querySelector('#signin-content').hidden,false);
 }finally{f.close();}
});
test('explicit sign-in never silently refreshes; pending MFA takes priority over remembered refresh',async()=>{
 const explicit=fixture({refresh:'synthetic-refresh'});try{await tick();assert.equal(explicit.d.querySelector('#signin-content').hidden,false);assert.equal(explicit.calls.filter(x=>x.url.endsWith('/auth/refresh')).length,0);}finally{explicit.close();}
 const pending=fixture({url:'https://sterling.example/login',refresh:'synthetic-refresh',continuation:{requires_totp:true,setup_required:false,challenge_token:'synthetic-pending',expires_at:Date.now()+60000}});
 try{await tick();assert.equal(pending.d.querySelector('#mfa-form').hidden,false);assert.equal(pending.d.querySelector('#signin-content').hidden,false);assert.equal(pending.calls.filter(x=>x.url.endsWith('/auth/refresh')).length,0);}finally{pending.close();}
});
