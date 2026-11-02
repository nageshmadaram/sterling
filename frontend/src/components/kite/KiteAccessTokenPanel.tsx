/** Optional, explicitly authorized disclosure of the current Kite access token.
 * No token is requested by the ordinary Kite status polling path.
 * Neither the token nor the authenticator setup key enters browser storage.
 */
import React,{useCallback,useEffect,useRef,useState} from 'react';
import {api} from '../../utils/api';

type MFAStatus={configured:boolean};
type Enrollment={secret:string;expires_in_s:number};
type Disclosed={access_token:string;expires_at_ms:number|null};

const url=(accountId:string)=>'/api/v1/kite/accounts/'+encodeURIComponent(accountId);
const surface:React.CSSProperties={marginTop:12,padding:12,border:'1px solid var(--t-border)',borderRadius:10};
const row:React.CSSProperties={display:'flex',gap:8,alignItems:'center',flexWrap:'wrap',marginTop:8};
const field:React.CSSProperties={minWidth:0,flex:'1 1 175px',padding:9,border:'1px solid var(--t-border)',borderRadius:6,background:'var(--t-bg)',color:'var(--t-bright)'};

export function KiteAccessTokenPanel({accountId}:{accountId:string}){
 const [configured,setConfigured]=useState<boolean|null>(null);
 const [password,setPassword]=useState('');
 const [setupKey,setSetupKey]=useState('');
 const [setupPending,setSetupPending]=useState(false);
 const [code,setCode]=useState('');
 const [accessToken,setAccessToken]=useState('');
 const [expiresAt,setExpiresAt]=useState<number|null>(null);
 const [visible,setVisible]=useState(false);
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState('');
 // Closing, changing accounts or losing focus revokes every in-flight secret response.
 const generation=useRef(0);
 const clearSecrets=useCallback(()=>{
  generation.current+=1;
  setAccessToken('');setVisible(false);setExpiresAt(null);setSetupKey('');setPassword('');setCode('');
 },[]);
 useEffect(()=>{
  let active=true;
  setConfigured(null);setSetupPending(false);setMessage('');clearSecrets();
  void api.get<MFAStatus>(url(accountId)+'/session-token-mfa')
   .then(x=>{if(active)setConfigured(x.configured);})
   .catch(()=>{if(active){setConfigured(null);setMessage('Token access authorization unavailable.');}});
  return()=>{active=false;clearSecrets();};
 },[accountId,clearSecrets]);
 useEffect(()=>{
  const revoke=()=>clearSecrets();
  const onVisibility=()=>{if(document.visibilityState!=='visible')revoke();};
  window.addEventListener('blur',revoke);
  document.addEventListener('visibilitychange',onVisibility);
  return()=>{window.removeEventListener('blur',revoke);document.removeEventListener('visibilitychange',onVisibility);};
 },[clearSecrets]);
 useEffect(()=>{
  if(!accessToken)return;
  const timer=window.setTimeout(()=>{setAccessToken('');setVisible(false);setExpiresAt(null);setMessage('Token hidden after 20 seconds.');},20_000);
  return()=>window.clearTimeout(timer);
 },[accessToken]);
 const enroll=async()=>{
  if(busy||!password)return;
  setBusy(true);setMessage('');
  const requestGeneration=generation.current;
  try{
   const result=await api.post<Enrollment>(url(accountId)+'/session-token-mfa/enroll',{current_password:password});
   if(generation.current!==requestGeneration)return;
   setSetupPending(true);setSetupKey(result.secret);
   setMessage('Enter this setup key into your authenticator app, then verify a new 6-digit code.');
  }catch{if(generation.current===requestGeneration)setMessage('Could not begin authenticator setup. Verify your Sterling password.');}
  finally{setPassword('');setBusy(false);}
 };
 const confirm=async()=>{
  if(busy||!/^[0-9]{6}$/.test(code))return;
  setBusy(true);setMessage('');
  const requestGeneration=generation.current;
  try{
   await api.post<MFAStatus>(url(accountId)+'/session-token-mfa/confirm',{code});
   if(generation.current!==requestGeneration)return;
   setConfigured(true);setSetupPending(false);setSetupKey('');setMessage('Authenticator enabled. Wait for a fresh code to reveal the token.');
  }catch{if(generation.current===requestGeneration)setMessage('Authenticator confirmation failed or expired.');}
  finally{setCode('');setBusy(false);}
 };
 const reveal=async()=>{
  if(busy||!/^[0-9]{6}$/.test(code))return;
  clearSecrets();setBusy(true);setMessage('');
  const requestGeneration=generation.current;
  try{
   const challenge=await api.post<{challenge_id:string}>(url(accountId)+'/session-token/challenge',{});
   if(generation.current!==requestGeneration)return;
   const response=await api.post<Disclosed>(url(accountId)+'/session-token/reveal',{code,challenge_id:challenge.challenge_id});
   if(generation.current!==requestGeneration)return;
   if(!response.access_token)throw Error('missing');
   setAccessToken(response.access_token);
   setExpiresAt(response.expires_at_ms);
   setVisible(false);setMessage('Access token fetched after live broker validation. Hidden by default.');
  }catch{if(generation.current===requestGeneration)setMessage('Token reveal denied. Check the authenticator code and active Kite session.');}
  finally{setCode('');setBusy(false);}
 };
 const copy=async()=>{
  if(!accessToken||!navigator.clipboard?.writeText)return setMessage('Secure clipboard unavailable.');
  try{await navigator.clipboard.writeText(accessToken);setMessage('Copied to clipboard. Clear clipboard after using this credential.');}
  catch{setMessage('Clipboard access was denied.');}
 };
 return <section aria-label="Kite access token" style={surface}>
  <strong>Access Token</strong>
  <p style={{fontSize:12,opacity:.8,margin:'6px 0'}}>The working broker credential is protected. A request token is single-use and cannot be recovered after login.</p>
  {configured===null && <p role="status">{message||'Checking authenticator availability…'}</p>}
  {configured===false && <>
   <p style={{fontSize:12}}>Set up a separate authenticator for secure token copying. Confirm your Sterling password first.</p>
   {!setupPending ? <div style={row}>
    <input aria-label="Current Sterling password for token setup" type="password" value={password} onChange={e=>setPassword(e.target.value)} autoComplete="current-password" style={field}/>
    <button type="button" disabled={!password||busy} onClick={()=>void enroll()}>Set up authenticator</button>
   </div> : <div>
    <p style={{fontSize:12}}>Add a time-based, 6-digit account in your authenticator using this setup key (manual entry):</p>
    {setupKey ? <code data-testid="kite-mfa-setup-key" style={{wordBreak:'break-all',userSelect:'text'}}>{setupKey}</code>
       : <small>Setup key hidden when the app lost focus. You can still confirm with a code from the authenticator.</small>}
   </div>}
  </>}
  {(configured||setupPending) && <div style={row}>
   <input aria-label="Authenticator code for token access" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={e=>setCode(e.target.value.replace(/\D/g,''))} placeholder="6-digit code" style={field}/>
   <button type="button" disabled={busy||!/^[0-9]{6}$/.test(code)} onClick={()=>void (configured?reveal():confirm())}>{busy?'Verifying…':configured?'Reveal token':'Confirm authenticator'}</button>
  </div>}
  {configured && <div style={row}>
   {accessToken
    ? <input aria-label="Kite access token value" type={visible?'text':'password'} readOnly value={accessToken} autoComplete="off" spellCheck={false} style={field}/>
    : <code aria-label="Masked access token" style={{...field,opacity:.65}}>••••••••••••••••</code>}
   <button type="button" disabled={!accessToken} onClick={()=>setVisible(value=>!value)}>{visible?'Hide':'Show'}</button>
   <button type="button" disabled={!accessToken} onClick={()=>void copy()}>Copy</button>
  </div>}
  {accessToken&&expiresAt&&<p style={{fontSize:12}}>Session expires: {new Date(expiresAt).toLocaleString()}</p>}
  {message&&configured!==null&&<p role="status" style={{fontSize:12,margin:'8px 0 0'}}>{message}</p>}
  <p style={{fontSize:11,opacity:.7,margin:'8px 0 0'}}>Token clears from this window after 20 seconds, on blur, or when the window closes. Copying to the clipboard exposes it outside Sterling.</p>
 </section>;
}
