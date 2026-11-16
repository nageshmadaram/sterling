/** Public login regression checks with synthetic data; no browser or live backend. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url));
const {JSDOM}=require('jsdom');
const html=readFileSync(new URL('../../frontend/public/login.html',import.meta.url),'utf8');
function fixture({appearance,theme,clipboard='123456',setup=false}={}) {
 const calls=[];
 const dom=new JSDOM(html,{url:'https://sterling.example/login?sterling_login=1',runScripts:'outside-only'});
 const w=dom.window;
 if(appearance)w.localStorage.setItem('sterling_appearance_v1',JSON.stringify(appearance));
 if(theme)w.localStorage.setItem('sterling_theme',theme);
 Object.defineProperty(w.navigator,'userAgent',{value:'Android'});
 Object.defineProperty(w.navigator,'clipboard',{value:{readText:async()=>clipboard,writeText:async()=>{}}});
 w.fetch=async(url,options)=>{calls.push({url,payload:options?.body});return {ok:true,json:async()=>url.endsWith('/auth/login')?{requires_totp:true,setup_required:setup,challenge_token:'synthetic-challenge'}:url.endsWith('/enroll/start')?{secret:'TESTONLY',otpauth_uri:'otpauth://totp/Sterling:test?secret=TESTONLY'}:{}};};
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
test('public login keeps inline accessible paste icon, mobile opener and explicit verification methods',async()=>{
 const f=fixture();try{
  await signIn(f);
  const paste=f.d.querySelector('#paste-code');assert.equal(paste.getAttribute('aria-label'),'Paste verification code');assert.ok(paste.querySelector('svg'));
  assert.equal(paste.parentElement,f.d.querySelector('#code').parentElement);
  assert.equal(f.d.querySelector('#open-existing').hidden,false);assert.match(f.d.querySelector('#open-existing').href,/^intent:/);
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
 const f=fixture({setup:true});try{await signIn(f);assert.equal(f.d.querySelector('#verification-method').hidden,true);assert.equal(f.d.querySelector('#setup-key').value,'TESTONLY');f.d.querySelector('#start-over').click();await tick();assert.equal(f.d.querySelector('#setup-key').value,'');assert.equal(f.d.querySelector('#password-form').hidden,false);}finally{f.close();}
});
