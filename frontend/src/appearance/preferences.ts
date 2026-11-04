import { useExperienceOptions, readExperienceOptions } from '../store/useExperienceOptions';
import { useIcons8Experience, readIcons8Options } from '../store/useIcons8Experience';
import { create } from 'zustand';
import { api } from '../utils/api';
import { isPreferenceKey, fitsPreference, MEDIA_PREFERENCE_KEYS } from './preferenceKeys';
import { useStore } from '../store/useStore';
import { useKiteSettings } from '../store/useKiteSettings';
import { useTickerPins } from '../store/useTickerPins';
import { useMobileExperience } from '../store/useMobileExperience';
import { useViewStore } from '../store/useViewStore';
import { useAppearance, DEFAULT_APPEARANCE, validateAppearance } from './store';
import { useReplayStore, loadPrefs, initialDraft } from '../hooks/useReplayStore';
import { DEFAULT_DENSITY, DENSITY_ORDER } from '../utils/viewportScale';
type Values = Record<string, string | null>;
type Response = { values: Values; initialized: boolean; rejected?: Record<string,string>; initialize_applied?: boolean | null };
const URL = '/api/v1/auth/preferences';
const OWNER = 'sterling.preferences.owner.v1';
let owner = '';
let pending: Values = {};
let busy = false;
let timer: ReturnType<typeof setTimeout> | undefined;
let retry: ReturnType<typeof setInterval> | undefined;
let installed = false;
let generation = 0;
let hydrating = false;
let needsRestore = false;
let restoring = false;
// Old backends repeatedly reject the same 422 batch. Avoid 5-second retry storms;
// explicit retries and newly edited settings still attempt immediately.
let backgroundRetryAfter = 0;
const originalSet = Storage.prototype.setItem;
const originalRemove = Storage.prototype.removeItem;
/** `transient`: Sterling was unreachable or restarting (network, 502/503/504), not a
 * rejected value. `since`: when the current run of failures began (0 = none). */
export const usePreferenceSync = create<{ state: 'loading'|'saved'|'pending'|'error'; error: string; transient?: boolean; since?: number }> (()=>({state:'loading',error:'',transient:false,since:0}));
/** A gateway answers 503 while the backend restarts for an update; that is not a storage fault. */
export const isTransientStatus=(status:number|undefined)=>status===undefined||status===0||status===502||status===503||status===504;
/** Record a failure, keeping the start of a continuing outage. */
function failed(status:number|undefined,error:string){
 const prev=usePreferenceSync.getState();
 const transient=isTransientStatus(status);
 usePreferenceSync.setState({state:'error',error,transient,since:prev.state==='error'&&prev.since?prev.since:Date.now()});
 // Recover quickly from a restart instead of waiting for the 5s background retry.
 if(transient){clearTimeout(timer);timer=setTimeout(()=>void flushPreferences(),2000);}
}
const outbox = (uid:string) => `sterling.preferences.pending.v1.${uid}`;
function savedOutbox(uid:string):Values {
 let values:Values={};
 try{const parsed:unknown=JSON.parse(localStorage.getItem(outbox(uid))??'{}');
  if(parsed&&typeof parsed==='object'&&!Array.isArray(parsed))values=parsed as Values;
 }catch{/* retain on disk for later recovery */}
 return Object.fromEntries(Object.entries(values).filter(([key,value])=>
  isPreferenceKey(key)&&(value===null||typeof value==='string')&&fitsPreference(key,value)));
}
function persistOutbox(uid:string) {try{originalSet.call(localStorage,outbox(uid),JSON.stringify(pending));}catch{/* quota: pending stays in memory and keeps retrying */}}
/** A rejected write is not acknowledgement. An older backend may respond
 * HTTP 422 to an entire batch even though the newer UI considers every key valid. */
function rejectedPatchError(keys:string[]):Error & {status:number}{
 return Object.assign(new Error('Backend rejected preference keys: '+keys.join(', ')),{status:422});
}
function serverRejected(result:Response,batch:Values):string[]{
 // Successful HTTP status alone is not evidence that a preference was stored.
 // The preferences API returns the authoritative owner-scoped snapshot.
 // For deletions, an absent/null server key is the expected acknowledgement.
 const rejected=new Set(Object.keys(result.rejected??{}).filter(key=>Object.prototype.hasOwnProperty.call(batch,key)));
 for(const [key,value] of Object.entries(batch)){
  const saved=result.values?.[key];
  if(value===null ? saved!=null : saved!==value)rejected.add(key);
 }
 return [...rejected];
}
type PatchAttempt={result:Response|undefined;rejected:string[]};
/** Preserve unacknowledged bootstrap/migration changes before any hydration
 * resets local caches. These are scoped to the authenticated owner only. */
function preserveRejectedBootstrap(uid:string,batch:Values,keys:string[]){
 if(!keys.length)return;
 const values={...savedOutbox(uid)};
 // An edit already queued for this owner is newer than the bootstrap snapshot.
 // A late failed initialization must never roll that newer edit backwards.
 for(const key of keys)if(!Object.prototype.hasOwnProperty.call(values,key))values[key]=batch[key];
 originalSet.call(localStorage,outbox(uid),JSON.stringify(values));
}
/** Initial imports cannot rely on in-memory pending state: the account owner
 * is only installed after hydration, and a rejected bootstrap must survive it. */
async function bootstrapPatch(uid:string,batch:Values,initializeOnly=false):Promise<Response>{
 if(initializeOnly){
  try{
   const result=await api.patch<Response>(URL,{values:batch,initialize_only:true});
   // When the backend reports a deliberate initialize_only no-op, use its
   // authoritative snapshot; never force this device's stale defaults over
   // another device's already-initialized preferences.
   const explicit=Object.keys(result.rejected??{}).filter(key=>Object.prototype.hasOwnProperty.call(batch,key));
   const applied=result.initialize_applied;
   const rejected=applied===false ? explicit
    : applied===true || !result.initialized
    ? serverRejected(result,batch) : explicit;
   // Legacy backends have no applied/no-op flag. Treat an initialized
   // snapshot as authoritative rather than risking a stale overwrite.
   if(rejected.length){preserveRejectedBootstrap(uid,batch,rejected);throw rejectedPatchError(rejected);}
   return result;
  }catch(error){
   if((error as {status?:number})?.status===422)preserveRejectedBootstrap(uid,batch,Object.keys(batch));
   throw error;
  }
 }
 const attempted=await compatiblePatch(batch);
 if(attempted.rejected.length){
  preserveRejectedBootstrap(uid,batch,attempted.rejected);
  throw rejectedPatchError(attempted.rejected);
 }
 if(!attempted.result)throw rejectedPatchError(Object.keys(batch));
 return attempted.result;
}

/** Legacy backends reject entire PATCH batches on the first unknown key.
 * Try individual keys for small batches so supported entries persist.
 * Bounded single-key fallback replaces recursive binary-split to prevent
 * O(n log n) HTTP request storms on large rejected batches. */
async function compatiblePatch(batch:Values):Promise<PatchAttempt>{
 try{
  const result=await api.patch<Response>(URL,{values:batch});
  return {result,rejected:serverRejected(result,batch)};
 }catch(error){
  if((error as {status?:number})?.status!==422)throw error;
  const entries=Object.entries(batch);
  if(entries.length<=1)return {result:undefined,rejected:entries.map(([key])=>key)};
  // Bounded single-key fallback: try each individually, max 12 per cycle.
  // Remaining entries beyond the cap stay pending for the next flush.
  const rejected:string[]=[];
  let lastResult:Response|undefined;
  for(const [key,value] of entries.slice(0,12)){
   try{
    const r=await api.patch<Response>(URL,{values:{[key]:value}});
    if(serverRejected(r,{[key]:value}).length)rejected.push(key);
    else lastResult=r;
   }catch{rejected.push(key);}
  }
  rejected.push(...entries.slice(12).map(([key])=>key));
  return {result:lastResult,rejected};
 }
}
/** Settle only accepted keys. Retain rejected and edited-in-flight keys in the
 * owner-scoped outbox until the backend accepts them after an update. */
async function sendBatch(uid:string,batch:Values):Promise<Response>{
 const {result,rejected}=await compatiblePatch(batch);
 if(owner===uid){
  const blocked=new Set(rejected);
  for(const [key,value] of Object.entries(batch))
   if(!blocked.has(key)&&pending[key]===value)delete pending[key];
  persistOutbox(uid);
 }
 if(rejected.length){
  console.warn('Sterling backend rejected settings; retaining their pending changes:',rejected);
  throw rejectedPatchError(rejected);
 }
 if(!result)throw rejectedPatchError(Object.keys(batch));
 return result;
}
function failureMessage(code:number|undefined):string{
 return code===422
  ? 'The backend rejected these settings (HTTP 422). Changes remain queued on this device. Update the backend and retry.'
  : code===413
  ? 'A saved preference is too large for the database API (HTTP 413). Changes remain queued.'
  : code===507
  ? 'Sterling database storage is full (HTTP 507). Preferences remain queued; free disk space on the Sterling host before retrying.'
  : code===502||code===503||code===504
  ? 'Sterling could not be reached (HTTP '+code+'), for example while it restarts for an update. Your settings are kept on this device and sync automatically.'
  : code===401||code===403
  ? 'Your session cannot save preferences (HTTP '+code+'). Sign in again; local changes remain queued.'
  : 'Preferences not saved to the database'+(code?' (HTTP '+code+')':'')+'. Local changes are preserved and retry automatically.';
}
function startRetryTimer() {
 clearInterval(retry);
 retry=setInterval(()=>{if(Date.now()<backgroundRetryAfter)return;if(needsRestore)void retryPreferenceRestore();else void flushPreferences();},5000);
}
function snapshot(): Values { const values:Values={}; for(let i=0;i<localStorage.length;i++){const key=localStorage.key(i)!;if(isPreferenceKey(key))values[key]=localStorage.getItem(key);} return values; }
/** Legacy UI-only cache was never in the preference-key allowlist. It must
 * not carry the previous operator's view/session state into another login. */
function clearLegacyAccountUiState() {
 for(const key of ['sterling_ui_state','sterling_underlying','sterling_app_mode',
  'sterling_engine_mode','sterling_v2_enabled','sterling.view',
  'kite_connect_section','kite_connect_tab','kite_terminal_mode',
  'kite_engine_pins','kite_detail_section_order','kite_detail_section_collapsed'])
  originalRemove.call(localStorage,key);
}
function uiState() { const s=useStore.getState();return {selectedUnderlying:s.selectedUnderlying,tradingMode:s.tradingMode,routerMode:s.routerMode,theme:s.theme,appMode:s.appMode,engineMode:s.engineMode,sterlingV2:s.sterlingV2,zoomLevel:s.zoomLevel,density:s.density,autoFitDensity:s.autoFitDensity}; }
function queue(key:string,value:string|null) { if(!owner||hydrating||!isPreferenceKey(key))return;if(!fitsPreference(key,value)){console.warn('Sterling setting too large to sync; kept on this device:',key);return;}pending[key]=value;persistOutbox(owner);usePreferenceSync.setState({state:'pending',error:''});clearTimeout(timer);timer=setTimeout(()=>void flushPreferences(),250); }
function install() {
 if(installed)return;installed=true;
 Storage.prototype.setItem=function(key,value){const k=String(key),v=String(value);if(this===localStorage&&this.getItem(k)===v)return;originalSet.call(this,k,v);if(this===localStorage)queue(k,v);};
 Storage.prototype.removeItem=function(key){const k=String(key);if(this===localStorage&&this.getItem(k)===null)return;originalRemove.call(this,k);if(this===localStorage)queue(k,null);};
 useStore.subscribe(()=>{if(owner&&!hydrating)localStorage.setItem('sterling_ui_state',JSON.stringify(uiState()));});
 window.addEventListener('pagehide',()=>void flushPreferences());
 window.addEventListener('online',()=>void flushPreferences());
}
export async function flushPreferences() {
 if(needsRestore){void retryPreferenceRestore();return;}
 if(!owner||busy||!Object.keys(pending).length)return;
 const uid=owner, batch={...pending};busy=true;
 try { await sendBatch(uid,batch);
  if(owner===uid){backgroundRetryAfter=0;usePreferenceSync.setState({state:Object.keys(pending).length?'pending':'saved',error:'',transient:false,since:0});}
 }catch (failure) {
  if(owner===uid){
   const status=(failure as {status?:number})?.status;
   if(status===422)backgroundRetryAfter=Date.now()+60_000;
   failed(status,failureMessage(status));
  }
 }
 finally {busy=false;if(owner===uid&&Object.keys(pending).length&&usePreferenceSync.getState().state!=='error')timer=setTimeout(()=>void flushPreferences(),250);}
}
export function stopPreferenceSync(){generation++;owner='';needsRestore=false;backgroundRetryAfter=0;clearTimeout(timer);clearInterval(retry);}
async function hydrateStores() {
 useExperienceOptions.setState({options:readExperienceOptions()});
 useIcons8Experience.setState({options:readIcons8Options()});
 const kiteRaw=localStorage.getItem('kite-settings');useKiteSettings.setState(useKiteSettings.getInitialState());if(kiteRaw!==null)originalSet.call(localStorage,'kite-settings',kiteRaw);else originalRemove.call(localStorage,'kite-settings');await useKiteSettings.persist.rehydrate();
 const pinsRaw=localStorage.getItem('sterling.kite.tickerPins.v1');useTickerPins.setState(useTickerPins.getInitialState());if(pinsRaw!==null)originalSet.call(localStorage,'sterling.kite.tickerPins.v1',pinsRaw);else originalRemove.call(localStorage,'sterling.kite.tickerPins.v1');await useTickerPins.persist.rehydrate();
 const read=(key:string,fallback:string)=>localStorage.getItem(key)??fallback;
 let saved:Record<string,unknown>={};try{saved=JSON.parse(read('sterling_ui_state','{}'));}catch{/* defaults */}
 const s=useStore.getState();
 s.setSelectedUnderlying(typeof saved.selectedUnderlying==='string'?saved.selectedUnderlying:read('sterling_underlying','NIFTY'));
 const theme=saved.theme??read('sterling_theme','light');s.setTheme(theme==='dark'||theme==='grey'?theme:'light');
 s.setAppMode((saved.appMode??read('sterling_app_mode','basic'))==='pro'?'pro':'basic');
 s.setEngineMode((saved.engineMode??read('sterling_engine_mode','sterling'))==='grok'?'grok':'sterling');
 s.setSterlingV2((saved.sterlingV2??(read('sterling_v2_enabled','false')==='true'))===true);
 s.setZoomLevel(Number(saved.zoomLevel??read('sterling_zoom','1'))||1);
 const density=saved.density??read('sterling_density',DEFAULT_DENSITY);s.setDensity(DENSITY_ORDER.includes(density as typeof DEFAULT_DENSITY)?density as typeof DEFAULT_DENSITY:DEFAULT_DENSITY);
 s.setAutoFitDensity((saved.autoFitDensity??(read('sterling_autofit','false')==='true'))===true);
 s.setTradingMode(typeof saved.tradingMode==='string'?saved.tradingMode:'swing');s.setRouterMode(typeof saved.routerMode==='string'?saved.routerMode:'live');
 useViewStore.setState({view:read('sterling.view','live')==='simulation'?'simulation':'live'});
 useMobileExperience.setState({style:read('sterling_mobile_style','app')==='full'?'full':'app'});
 try{useAppearance.getState().replace(validateAppearance(JSON.parse(read('sterling_appearance_v1','{}'))));}catch{useAppearance.getState().replace(DEFAULT_APPEARANCE);}
 const prefs=loadPrefs();useReplayStore.setState({open:prefs.open,mode:prefs.mode,prevMode:prefs.mode,height:prefs.height,tab:prefs.tab,draft:initialDraft()});
}
/** Restore remote preferences after offline startup. Never clear locally queued edits
 * until the backend confirms them, and never overwrite edits made while awaiting
 * the response. The authenticated session gate remains the access authority. */
export async function retryPreferenceRestore() {
 if(!needsRestore||!owner||restoring)return;
 const uid=owner,run=generation;restoring=true;
 try{
  let result=await api.get<Response>(URL);
  if(run!==generation||owner!==uid)return;
  if(!result.initialized) {
   // This account's local cache was explicitly isolated before fallback.
   // Do not discard it if the database is empty after a server restart.
   const initial=Object.fromEntries(Object.entries(snapshot()).filter(([key,value])=>
    value===null||(typeof value==='string'&&new Blob([value]).size<=(key.startsWith('sterling.tv.')?500000:200000))));
   result=await bootstrapPatch(uid,initial,true);
   if(run!==generation||owner!==uid)return;
  }
  // Capture only the current owner's outbox. A save succeeds only with an
  // explicit server acknowledgement; newer edits made during flight remain.
  const batch={...pending};
  if(Object.keys(batch).length) {
   result=(await sendBatch(uid,batch))??result;
   if(run!==generation||owner!==uid)return;
  }
  if(run!==generation||owner!==uid)return;
  // The server is authoritative for unchanged keys. The local outbox wins for
  // edits made since the request started, including explicit removals.
  hydrating=true;
  try{
   for(const key of Object.keys(snapshot()))originalRemove.call(localStorage,key);
   for(const [key,value] of Object.entries(result.values))
    if(isPreferenceKey(key)&&value!==null)originalSet.call(localStorage,key,value);
   for(const [key,value] of Object.entries(pending))
    if(value===null)originalRemove.call(localStorage,key);
    else originalSet.call(localStorage,key,value);
   await hydrateStores();
  }finally{hydrating=false;}
  if(run!==generation||owner!==uid)return;
  needsRestore=false;
  window.dispatchEvent(new CustomEvent('sterling-preferences-hydrated',{detail:{ownerChanged:false}}));
  usePreferenceSync.setState({state:Object.keys(pending).length?'pending':'saved',error:'',transient:false,since:0});
  // The validated stores may normalize preferences as they hydrate.
  for(const [key,value] of Object.entries(snapshot()))
   if(result.values[key]!==value&&!(key in pending))queue(key,value);
 }catch(failure){
  // Report the real cause; a rejected value or expired session is not an
  // unreachable database.
  if(run===generation&&owner===uid){
   const status=(failure as {status?:number})?.status;
   if(status===422)backgroundRetryAfter=Date.now()+60_000;
   failed(status,failureMessage(status)+' Sterling is using this account\'s local settings meanwhile.');
  }
 }finally{restoring=false;}
}
export async function startPreferenceSync(uid:string,load?:()=>Promise<Response>) {
 stopPreferenceSync();const run=generation;install();usePreferenceSync.setState({state:'loading',error:''});
 const prior=localStorage.getItem(OWNER);
 const mediaFits=(key:string,value:unknown)=>typeof value==='string'&&fitsPreference(key,value);
 // Preserve an account's last-good snapshot before touching any cache keys.
 if(prior){
  // A backup is best-effort only. Large TV/Radio catalogues can exhaust the
  // browser's storage quota; failure to duplicate the cache must never block
  // app startup or discard the existing owner-scoped settings.
  try{originalSet.call(localStorage,`sterling.preferences.backup.v1.${prior}`,JSON.stringify(snapshot()));}
  catch{/* original cache remains untouched */}
 }
 let result:Response|undefined;
 try{
  result=await (load?load():api.get<Response>(URL));if(run!==generation)return;
  const migratable=Object.fromEntries(Object.entries(snapshot()).filter(([key,value])=>fitsPreference(key,value)));
  if(!result.initialized){const initial=(!prior||prior===uid)?migratable:{};result=await bootstrapPatch(uid,initial,true);}
  if(run!==generation)return;
  if(!prior||prior===uid){
   const media=Object.fromEntries(Object.entries(migratable).filter(([key])=>MEDIA_PREFERENCE_KEYS.has(key)&&!(key in result!.values)));
   // Legacy unowned TV v13 keys remain excluded by the key allowlist.
   if(Object.keys(media).length){result=await bootstrapPatch(uid,media);if(run!==generation)return;}
  }
  const queued=savedOutbox(uid);
  if(Object.keys(queued).length){
   const attempted=await compatiblePatch(queued);
   if(run!==generation)return;
   if(attempted.result)result=attempted.result;
   const rejected=attempted.rejected;
   if(rejected.length){
    // Accepted values are durable; retry only entries actually rejected.
    const outstanding=Object.fromEntries(rejected.map(key=>[key,queued[key]])) as Values;
    originalSet.call(localStorage,outbox(uid),JSON.stringify(outstanding));
    throw rejectedPatchError(rejected);
   }
   originalRemove.call(localStorage,outbox(uid));
  }
  if(run!==generation)return;
  hydrating=true;
  try{
   if(prior&&prior!==uid)clearLegacyAccountUiState();
   for(const key of Object.keys(snapshot()))originalRemove.call(localStorage,key);
   for(const [key,value] of Object.entries(result!.values))if(isPreferenceKey(key)&&value!==null)originalSet.call(localStorage,key,value);
   await hydrateStores();originalSet.call(localStorage,OWNER,uid);
  }finally{hydrating=false;}
  if(run!==generation)return;
  owner=uid;pending={};needsRestore=false;
  window.dispatchEvent(new CustomEvent('sterling-preferences-hydrated',{detail:{ownerChanged:prior!==uid}}));
  usePreferenceSync.setState({state:'saved',error:'',transient:false,since:0});startRetryTimer();
  const after=snapshot();for(const [key,value] of Object.entries(after))if(result!.values[key]!==value)queue(key,value);
 }catch(failure){
  if(run!==generation)return;
  const status=(failure as {status?:number})?.status;
  // Do not turn an expired/forbidden session into a preference-only bypass.
  if(status===401||status===403)throw failure;
  const cachedOwner=prior===uid;
  const queued=savedOutbox(uid);
  // If GET succeeded, its values are authoritative; otherwise only load
  // cache already attributed to this exact user. Never display the previous
  // user's cache or an unowned browser's legacy settings.
  hydrating=true;
  try{
   if(prior!==uid)clearLegacyAccountUiState();
   // A remote DB that has never initialized has no authoritative settings.
   // Preserve the verified owner's cache if the initialize write just failed.
   if((result?.initialized??false)||!cachedOwner){
    for(const key of Object.keys(snapshot()))originalRemove.call(localStorage,key);
    if(result?.initialized)for(const [key,value] of Object.entries(result.values))
     if(isPreferenceKey(key)&&value!==null)originalSet.call(localStorage,key,value);
   }
   for(const [key,value] of Object.entries(queued)){
    if(value===null)originalRemove.call(localStorage,key);
    else originalSet.call(localStorage,key,value);
   }
   await hydrateStores();
   originalSet.call(localStorage,OWNER,uid);
  }finally{hydrating=false;}
  if(run!==generation)return;
  owner=uid;pending=queued;needsRestore=true;
  // If a migration failed after a successful GET, retain the same owner's
  // not-yet-imported media rather than quietly losing it on a later refresh.
  if(result&&cachedOwner){
   let backup:Values={};
   try{
    const parsed:unknown=JSON.parse(localStorage.getItem(`sterling.preferences.backup.v1.${uid}`)||'{}');
    if(parsed&&typeof parsed==='object'&&!Array.isArray(parsed))backup=parsed as Values;
   }catch{/* an invalid optional backup must not turn fallback into a fatal gate */}
   for(const [key,value] of Object.entries(backup))
    if(MEDIA_PREFERENCE_KEYS.has(key)&&!(key in result.values)&&!(key in pending)&&mediaFits(key,value))
     pending[key]=value;
   persistOutbox(uid);
  }
  const explanation=status===422
   ? 'Preferences migration was rejected by the backend (HTTP 422).'
   : status===413
   ? 'Saved preferences exceed the server size limit (HTTP 413).'
   : status===507
   ? 'Sterling database storage is full (HTTP 507).'
   : 'Preferences database could not be reached (HTTP '+(status??'network')+').';
  failed(status,explanation+' Sterling is using this account\'s local settings; unsaved changes are queued for retry.');
  window.dispatchEvent(new CustomEvent('sterling-preferences-hydrated',{detail:{ownerChanged:prior!==uid}}));
  startRetryTimer();
 }
}
