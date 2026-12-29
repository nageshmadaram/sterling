import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest';
const get=vi.fn(),patch=vi.fn();
vi.mock('../utils/api',()=>({api:{get:(...args:unknown[])=>get(...args),patch:(...args:unknown[])=>patch(...args)}}));
import { startPreferenceSync,stopPreferenceSync,flushPreferences,retryPreferenceRestore,usePreferenceSync } from './preferences';
import { useKiteSettings } from '../store/useKiteSettings';
import { useAppearance, APPEARANCE_KEY } from './store';
import { isPreferenceKey } from './preferenceKeys';
beforeEach(()=>{stopPreferenceSync();localStorage.clear();get.mockReset();patch.mockReset();patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));});
afterEach(()=>stopPreferenceSync());
describe('Database preferences',()=>{
 it('excludes credentials and broker protection state',()=>{expect(isPreferenceKey('sterling.auth.access')).toBe(false);expect(isPreferenceKey('sterling.kite.pending-protection.v1')).toBe(false);expect(isPreferenceKey('sterling_appearance_v1')).toBe(true);});
 it('hydrates authoritative settings before changes and patches only changed keys',async()=>{
 const saved=JSON.stringify({version:8,state:{defaultSignalEngine:'snapback'}});
 get.mockResolvedValue({values:{'kite-settings':saved,sterling_theme:'dark'},initialized:true});
 await startPreferenceSync('alice');
 expect(useKiteSettings.getState().defaultSignalEngine).toBe('snapback');
 await flushPreferences();patch.mockClear();localStorage.setItem('sterling_theme','light');await flushPreferences();
 expect(patch).toHaveBeenLastCalledWith('/api/v1/auth/preferences',{values:{sterling_theme:'light'}});
 });
 it('retains failed saves and retries them',async()=>{
 get.mockResolvedValue({values:{},initialized:true});await startPreferenceSync('alice');await flushPreferences();
 patch.mockRejectedValueOnce(new Error('offline'));localStorage.setItem('sterling_theme','dark');await flushPreferences();expect(usePreferenceSync.getState().state).toBe('error');
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toContain('dark');
 await flushPreferences();expect(usePreferenceSync.getState().state).toBe('saved');
 });
 it('does not migrate another operators cached settings',async()=>{
 localStorage.setItem('sterling.preferences.owner.v1','alice');localStorage.setItem('sterling_theme','dark');get.mockResolvedValue({values:{},initialized:false});
 await startPreferenceSync('bob');expect(patch.mock.calls[0][1]).toEqual({values:{},initialize_only:true});expect(localStorage.getItem('sterling_theme')).toBe('light');
 });
 it('saves media changes and clears them when another user signs in',async()=>{
 const key='sterling.radio.omnicast_v11_config';
 get.mockResolvedValue({values:{[key]:'{"startupStationId":"alice-fm"}'},initialized:true});
 await startPreferenceSync('alice');await flushPreferences();patch.mockClear();
 localStorage.setItem(key,'{"startupStationId":"new-fm"}');await flushPreferences();
 expect(patch).toHaveBeenLastCalledWith('/api/v1/auth/preferences',{values:{[key]:'{"startupStationId":"new-fm"}'}});
 get.mockResolvedValue({values:{},initialized:true});await startPreferenceSync('bob');
 expect(localStorage.getItem(key)).toBeNull();
 });

 it('migrates existing media settings when an account already has server preferences',async()=>{
 const key='sterling.tv.streamos_startup_channel_v14';
 localStorage.setItem('sterling.preferences.owner.v1','alice');localStorage.setItem(key,'{"name":"My TV"}');
 get.mockResolvedValue({values:{sterling_theme:'dark'},initialized:true});
 patch.mockImplementation(async(_url,body)=>({values:{sterling_theme:'dark',...body.values},initialized:true}));
 await startPreferenceSync('alice');
 expect(patch).toHaveBeenCalledWith('/api/v1/auth/preferences',{values:{[key]:'{"name":"My TV"}'}});
 expect(localStorage.getItem(key)).toBe('{"name":"My TV"}');
 });

});

it('does not revive unowned legacy TV even for the recorded browser owner',async()=>{
 const legacy='sterling.tv.streamos_favs_v13',key='sterling.tv.streamos_favs_v14';
 localStorage.setItem('sterling.preferences.owner.v1','alice');localStorage.setItem(legacy,'[]');
 get.mockResolvedValue({values:{},initialized:true});patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await startPreferenceSync('alice');expect(localStorage.getItem(key)).toBeNull();expect(localStorage.getItem(legacy)).toBe('[]');
 get.mockResolvedValue({values:{[key]:null},initialized:true});await startPreferenceSync('alice');expect(localStorage.getItem(key)).toBeNull();
 get.mockResolvedValue({values:{},initialized:true});await startPreferenceSync('bob');expect(localStorage.getItem(key)).toBeNull();
});

it('does not stall first sync on an oversized Unicode media cache',async()=>{
 const key='sterling.tv.streamos_favs_v14';localStorage.setItem('sterling.preferences.owner.v1','alice');localStorage.setItem(key,'త'.repeat(170000));
 get.mockResolvedValue({values:{},initialized:false});patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await startPreferenceSync('alice');expect(patch.mock.calls.every(call=>call[1].values[key]===undefined)).toBe(true);expect(localStorage.getItem(key)).toBeNull();
});

it('saves caption appearance for its owner and clears it on an account change',async()=>{
 const key='sterling.tv.streamos_sub_style_v14';const saved=JSON.stringify({size:125,color:'#ffcc00',bg:0.7});
 get.mockResolvedValue({values:{[key]:saved},initialized:true});
 await startPreferenceSync('alice');await flushPreferences();
 expect(localStorage.getItem(key)).toBe(saved);patch.mockClear();
 const changed=JSON.stringify({size:150,color:'#ffffff',bg:0.5});
 localStorage.setItem(key,changed);await flushPreferences();
 expect(patch).toHaveBeenLastCalledWith('/api/v1/auth/preferences',{values:{[key]:changed}});
 get.mockResolvedValue({values:{},initialized:true});await startPreferenceSync('bob');
 expect(localStorage.getItem(key)).toBeNull();
});

it('initializes a fresh account using only supported preference keys',async()=>{
 localStorage.setItem('sterling_theme','light');
 localStorage.setItem('sterling_ui_state','{"theme":"dark","routerMode":"live"}');
 get.mockResolvedValue({values:{},initialized:false});
 patch.mockImplementation(async(_url,body)=>{
  if(Object.keys(body.values).some(key=>!isPreferenceKey(key))) throw new Error('422 Unsupported preference key');
  return {values:body.values,initialized:true};
 });
 await expect(startPreferenceSync('new-radio-user')).resolves.toBeUndefined();
 expect(patch).toHaveBeenCalledWith('/api/v1/auth/preferences',{values:{sterling_theme:'light'},initialize_only:true});
 expect(patch.mock.calls.every(call=>!('sterling_ui_state' in call[1].values))).toBe(true);
 expect(usePreferenceSync.getState().state).not.toBe('error');
});

it('does not enqueue unchanged preferences or missing-key removals during repeated UI updates',async()=>{
 get.mockResolvedValue({values:{sterling_theme:'light'},initialized:true});await startPreferenceSync('alice');await flushPreferences();patch.mockClear();
 for(let i=0;i<100;i++){localStorage.setItem('sterling_theme','light');localStorage.removeItem('sterling.tv.streamos_sub_style_v14');}
 await flushPreferences();expect(patch).not.toHaveBeenCalled();expect(usePreferenceSync.getState().state).toBe('saved');
 localStorage.setItem('sterling_theme','dark');await flushPreferences();expect(patch).toHaveBeenCalledWith('/api/v1/auth/preferences',{values:{sterling_theme:'dark'}});
});

it('allows legitimate board filters but excludes invalid keys that poison a database patch',()=>{
 expect(isPreferenceKey('sterling.board.filters.v1.nifty')).toBe(true);
 expect(isPreferenceKey('sterling.board.hidden.v2.user-layout')).toBe(true);
 expect(isPreferenceKey('sterling.board.filters.v1.bad/key')).toBe(false);
 expect(isPreferenceKey('sterling.board.filters.v1.')).toBe(false);
});

it('does not overwrite newer owner-queued edits with a rejected bootstrap snapshot',async()=>{
 localStorage.setItem('sterling.preferences.owner.v1','alice');
 localStorage.setItem('sterling_theme','light');
 localStorage.setItem('sterling.preferences.pending.v1.alice',JSON.stringify({sterling_theme:'dark'}));
 get.mockResolvedValue({values:{},initialized:false});
 patch.mockRejectedValueOnce(Object.assign(new Error('Legacy backend cannot initialize'),{status:422}));
 await startPreferenceSync('alice');
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(JSON.parse(localStorage.getItem('sterling.preferences.pending.v1.alice')||'{}')).toMatchObject({sterling_theme:'dark'});
 expect(localStorage.getItem('sterling_theme')).toBe('dark');
});

it('preserves fresh-owner settings when initialization claims applied but no value was saved',async()=>{
 localStorage.setItem('sterling_theme','dark');
 get.mockResolvedValue({values:{},initialized:false});
 patch.mockResolvedValueOnce({values:{},initialized:true,initialize_applied:true});
 await startPreferenceSync('new-owner');
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(localStorage.getItem('sterling_theme')).toBe('dark');
 expect(JSON.parse(localStorage.getItem('sterling.preferences.pending.v1.new-owner')||'{}')).toMatchObject({sterling_theme:'dark'});
 get.mockResolvedValue({values:{},initialized:true});
 patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await retryPreferenceRestore();
 await flushPreferences(); // hydration may normalize stores; the debounced flush saves them
 expect(usePreferenceSync.getState().state).toBe('saved');
 expect(localStorage.getItem('sterling_theme')).toBe('dark');
});

it('does not overwrite settings another device initialized concurrently',async()=>{
 localStorage.setItem('sterling_theme','dark');
 get.mockResolvedValue({values:{},initialized:false});
 patch.mockResolvedValueOnce({values:{sterling_theme:'light'},initialized:true,initialize_applied:false});
 await startPreferenceSync('new-owner');
 await flushPreferences();
 expect(localStorage.getItem('sterling_theme')).toBe('light');
 expect(patch.mock.calls.slice(1).some(([,body])=>'sterling_theme' in body.values)).toBe(false);
 expect(localStorage.getItem('sterling.preferences.pending.v1.new-owner')??'{}').toBe('{}');
 expect(usePreferenceSync.getState().state).toBe('saved');
});

it('never reports saved when HTTP 200 omits the submitted preference',async()=>{
 get.mockResolvedValue({values:{},initialized:true});
 await startPreferenceSync('alice');await flushPreferences();
 patch.mockResolvedValueOnce({values:{},initialized:true});
 localStorage.setItem('sterling_theme','dark');
 await flushPreferences();
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(usePreferenceSync.getState().error).toContain('HTTP 422');
 expect(JSON.parse(localStorage.getItem('sterling.preferences.pending.v1.alice')||'{}')).toEqual({sterling_theme:'dark'});
 await flushPreferences();
 expect(usePreferenceSync.getState().state).toBe('saved');
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toBe('{}');
});

it('keeps unsupported media imports durable when bootstrap is rejected',async()=>{
 const key='sterling.tv.streamos_favs_v14',value='["test-station"]';
 localStorage.setItem('sterling.preferences.owner.v1','alice');
 localStorage.setItem(key,value);
 get.mockResolvedValue({values:{sterling_theme:'light'},initialized:true});
 patch.mockRejectedValueOnce(Object.assign(new Error('Legacy media key'),{status:422}));
 await startPreferenceSync('alice');
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(localStorage.getItem(key)).toBe(value);
 expect(JSON.parse(localStorage.getItem('sterling.preferences.pending.v1.alice')||'{}')).toMatchObject({[key]:value});
 get.mockResolvedValue({values:{sterling_theme:'light'},initialized:true});
 patch.mockImplementation(async(_url,body)=>({values:{sterling_theme:'light',...body.values},initialized:true}));
 await retryPreferenceRestore();
 await flushPreferences();
 expect(localStorage.getItem(key)).toBe(value);
 expect(usePreferenceSync.getState().state).toBe('saved');
});

it('never drops a preference on HTTP 422 from an older backend, and retries after recovery',async()=>{
 get.mockResolvedValue({values:{},initialized:true});
 await startPreferenceSync('alice');
 // An older backend rejects the key on every attempt (including split retries).
 patch.mockImplementation(async(_url,body)=>{
  if('sterling_theme' in body.values)throw Object.assign(new Error('Unsupported preference key'),{status:422});
  return {values:body.values,initialized:true};
 });
 localStorage.setItem('sterling_theme','dark');
 await flushPreferences();
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(usePreferenceSync.getState().error).toContain('HTTP 422');
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toContain('"sterling_theme":"dark"');
 expect(localStorage.getItem('sterling_theme')).toBe('dark');
 patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await flushPreferences();
 expect(usePreferenceSync.getState().state).toBe('saved');
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toBe('{}');
});

it('does not mark partially rejected values as saved; retries only rejected keys',async()=>{
 get.mockResolvedValue({values:{},initialized:true});
 await startPreferenceSync('alice');await flushPreferences();
 const warn=vi.spyOn(console,'warn').mockImplementation(()=>{});
 localStorage.setItem('sterling.pcr.desk.v2','x'.repeat(200001));
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')??'').not.toContain('sterling.pcr.desk.v2');
 patch.mockResolvedValueOnce({values:{sterling_theme:'dark'},initialized:true,rejected:{'kite-settings':'unsupported_key'}});
 localStorage.setItem('sterling_theme','dark');
 localStorage.setItem('kite-settings','{}');
 await flushPreferences();
 expect(usePreferenceSync.getState().state).toBe('error');
 const outstanding=JSON.parse(localStorage.getItem('sterling.preferences.pending.v1.alice')||'{}');
 expect(outstanding).toEqual({'kite-settings':'{}'});
 patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await flushPreferences();
 expect(patch).toHaveBeenLastCalledWith('/api/v1/auth/preferences',{values:{'kite-settings':'{}'}});
 expect(usePreferenceSync.getState().state).toBe('saved');
 warn.mockRestore();
});

it('salvages accepted settings from an older backend that rejects the batch',async()=>{
 get.mockResolvedValue({values:{},initialized:true});
 await startPreferenceSync('alice');
 patch.mockImplementation(async(_url,body)=>{
  const keys=Object.keys(body.values);
  if(keys.includes('kite-settings'))throw Object.assign(new Error('422 legacy key'),{status:422});
  return {values:body.values,initialized:true};
 });
 localStorage.setItem('sterling_theme','dark');
 localStorage.setItem('kite-settings','{}');
 await flushPreferences();
 // Startup normalization may add keys to the batch; assert the salvage behaviour.
 const sent=patch.mock.calls.map(([,body])=>body.values as Record<string,string>);
 expect(sent.some(values=>values.sterling_theme==='dark'&&values['kite-settings']==='{}')).toBe(true);
 expect(sent.some(values=>values.sterling_theme==='dark'&&!('kite-settings' in values))).toBe(true);
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(JSON.parse(localStorage.getItem('sterling.preferences.pending.v1.alice')||'{}')).toEqual({'kite-settings':'{}'});
 patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await flushPreferences();
 expect(usePreferenceSync.getState().state).toBe('saved');
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toBe('{}');
});

it('preserves an owner-scoped outbox across startup when an old backend rejects replay',async()=>{
 localStorage.setItem('sterling.preferences.owner.v1','alice');
 localStorage.setItem('sterling.preferences.pending.v1.alice',JSON.stringify({sterling_theme:'dark'}));
 localStorage.setItem('sterling_theme','dark');
 get.mockResolvedValue({values:{sterling_theme:'light'},initialized:true});
 patch.mockRejectedValueOnce(Object.assign(new Error('Unsupported preference key'),{status:422}));
 await startPreferenceSync('alice');
 expect(usePreferenceSync.getState().state).toBe('error');
 expect(localStorage.getItem('sterling_theme')).toBe('dark');
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toContain('dark');
 get.mockResolvedValue({values:{sterling_theme:'light'},initialized:true});
 patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:true}));
 await retryPreferenceRestore();
 expect(localStorage.getItem('sterling_theme')).toBe('dark');
 await flushPreferences(); // hydration may normalize stores; the debounced flush saves them
 expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toBe('{}');
 expect(usePreferenceSync.getState().state).toBe('saved');
});

it('reports the real cause when restore fails instead of claiming the database is unreachable',async()=>{
 localStorage.setItem('sterling.preferences.owner.v1','alice');
 get.mockRejectedValueOnce(Object.assign(new Error('Database unavailable'),{status:503}));
 await startPreferenceSync('alice');
 get.mockRejectedValueOnce(Object.assign(new Error('Forbidden'),{status:403}));
 await retryPreferenceRestore();
 expect(usePreferenceSync.getState().error).toContain('HTTP 403');
 expect(usePreferenceSync.getState().error).not.toMatch(/unreachable/i);
});


describe('non-blocking preference startup when SQLite is unavailable',()=>{
 const unavailable=()=>Object.assign(new Error('Database unavailable'),{status:503});

 it('opens with a verified owner cache and restores database values when the connection returns',async()=>{
  localStorage.setItem('sterling.preferences.owner.v1','alice');
  localStorage.setItem('sterling_theme','dark');
  get.mockRejectedValueOnce(unavailable());
  await expect(startPreferenceSync('alice')).resolves.toBeUndefined();
  expect(localStorage.getItem('sterling_theme')).toBe('dark');
  expect(usePreferenceSync.getState().state).toBe('error');
  expect(usePreferenceSync.getState().error).toMatch(/could not be reached \(HTTP 503\)/i);
  get.mockResolvedValueOnce({values:{sterling_theme:'light'},initialized:true});
  await retryPreferenceRestore();
  expect(localStorage.getItem('sterling_theme')).toBe('light');
  await flushPreferences();
  expect(usePreferenceSync.getState().state).toBe('saved');
 });

 it('does not reveal previous user settings during fallback or recovery',async()=>{
  localStorage.setItem('sterling.preferences.owner.v1','alice');
  localStorage.setItem('sterling_theme','dark');
  localStorage.setItem('sterling.tv.streamos_favs_v14','["alice-private"]');
  get.mockRejectedValueOnce(unavailable());
  await startPreferenceSync('bob');
  expect(localStorage.getItem('sterling.tv.streamos_favs_v14')).toBeNull();
  expect(localStorage.getItem('sterling_theme')).toBe('light');
  expect(localStorage.getItem('sterling.preferences.owner.v1')).toBe('bob');
  get.mockResolvedValueOnce({values:{sterling_theme:'grey'},initialized:true});
  await retryPreferenceRestore();
  expect(localStorage.getItem('sterling_theme')).toBe('grey');
  expect(localStorage.getItem('sterling.tv.streamos_favs_v14')).toBeNull();
 });

 it('does not trust an unowned legacy cache if the settings API is down',async()=>{
  localStorage.setItem('sterling.tv.streamos_favs_v14','["unowned"]');
  localStorage.setItem('sterling_theme','dark');
  get.mockRejectedValueOnce(unavailable());
  await startPreferenceSync('new-account');
  expect(localStorage.getItem('sterling.tv.streamos_favs_v14')).toBeNull();
  expect(localStorage.getItem('sterling_theme')).toBe('light');
 });

 it('preserves verified cached preferences when first database initialization cannot write',async()=>{
  localStorage.setItem('sterling.preferences.owner.v1','alice');
  localStorage.setItem('sterling_theme','dark');
  get.mockResolvedValueOnce({values:{},initialized:false});
  patch.mockRejectedValueOnce(unavailable());
  await startPreferenceSync('alice');
  expect(usePreferenceSync.getState().state).toBe('error');
  expect(localStorage.getItem('sterling_theme')).toBe('dark');
  get.mockResolvedValueOnce({values:{},initialized:false});
  patch.mockImplementation(async(_url,body)=>({values:body.values,initialized:!!Object.keys(body.values).length}));
  await retryPreferenceRestore();
  expect(usePreferenceSync.getState().state).toBe('saved');
  expect(patch).toHaveBeenLastCalledWith('/api/v1/auth/preferences',
   {values:expect.objectContaining({sterling_theme:'dark'}),initialize_only:true});
 });

 it('keeps an offline edit in the owner-scoped outbox until the server confirms it',async()=>{
  localStorage.setItem('sterling.preferences.owner.v1','alice');
  localStorage.setItem('sterling_theme','light');
  get.mockRejectedValueOnce(unavailable());
  await startPreferenceSync('alice');
  localStorage.setItem('sterling_theme','dark');
  expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toContain('dark');
  get.mockResolvedValueOnce({values:{sterling_theme:'light'},initialized:true});
  patch.mockImplementation(async(_url,body)=>({values:{...body.values},initialized:true}));
  await retryPreferenceRestore();
  expect(patch).toHaveBeenCalledWith('/api/v1/auth/preferences',{values:{sterling_theme:'dark'}});
  expect(localStorage.getItem('sterling_theme')).toBe('dark');
  await flushPreferences(); // hydration may normalize stores; the debounced flush saves them
  expect(usePreferenceSync.getState().state).toBe('saved');
 });

 it('does not bypass operator authentication on a 401 settings response',async()=>{
  get.mockRejectedValueOnce(Object.assign(new Error('Unauthorized'),{status:401}));
  await expect(startPreferenceSync('alice')).rejects.toMatchObject({status:401});
  expect(usePreferenceSync.getState().state).not.toBe('saved');
 });

 it('retains offline changes when retry still fails and succeeds on a later retry',async()=>{
  localStorage.setItem('sterling.preferences.owner.v1','alice');
  get.mockRejectedValueOnce(unavailable());
  await startPreferenceSync('alice');
  localStorage.setItem('sterling_theme','dark');
  get.mockRejectedValueOnce(unavailable());
  await retryPreferenceRestore();
  expect(usePreferenceSync.getState().state).toBe('error');
  expect(localStorage.getItem('sterling.preferences.pending.v1.alice')).toContain('dark');
  get.mockResolvedValueOnce({values:{sterling_theme:'light'},initialized:true});
  patch.mockImplementation(async(_url,body)=>({values:{...body.values},initialized:true}));
  await retryPreferenceRestore();
  expect(localStorage.getItem('sterling_theme')).toBe('dark');
  await flushPreferences();
  expect(usePreferenceSync.getState().state).toBe('saved');
 });
});

it('restores and saves each account starting screen without leaking it to the next account',async()=>{
 get.mockResolvedValue({values:{[APPEARANCE_KEY]:JSON.stringify({startScreen:'overview'})},initialized:true});
 await startPreferenceSync('alice');await flushPreferences();patch.mockClear();
 expect(useAppearance.getState().settings.startScreen).toBe('overview');
 useAppearance.getState().update({startScreen:'chooser'});await flushPreferences();
 const sent=patch.mock.calls.at(-1)?.[1].values[APPEARANCE_KEY];
 expect(JSON.parse(sent).startScreen).toBe('chooser');
 get.mockResolvedValue({values:{[APPEARANCE_KEY]:JSON.stringify({startScreen:'overview'})},initialized:true});
 await startPreferenceSync('alice');
 expect(useAppearance.getState().settings.startScreen).toBe('overview');
 get.mockResolvedValue({values:{},initialized:true});await startPreferenceSync('bob');
 expect(useAppearance.getState().settings.startScreen).toBe('chooser');
});

it('recognizes encoded Studio edition and layout preference keys safely',async()=>{
 const {isPreferenceKey,fitsPreference}=await import('./preferenceKeys');
 const keys=[
  'sterling.ui.edition.v1:live:member',
  'sterling.ui.edition.v1:simulation:sim%3Adefault',
  'sterling.ui.edition.v1:tenant%2Fa:user%3Ab',
  'sterling.ui.studio.layout.v1:live:user%40example.com',
 ];
 for(const key of keys){
  expect(isPreferenceKey(key)).toBe(true);
  expect(fitsPreference(key,JSON.stringify({schema:1,edition:'studio',tone:'dark',density:'compact',inspectorWidth:384,pinned:false,revision:1}))).toBe(true);
 }
 expect(isPreferenceKey('sterling.ui.edition.v1:live:bad space')).toBe(false);
 expect(isPreferenceKey('sterling.ui.edition.v1:only-one-part')).toBe(false);
});

it('queues Studio edition changes and refreshes edition and layout stores on hydration',async()=>{
 const {useEditionStore,storageKey}=await import('../studio/editionStore');
 const {useStudioWorkbench}=await import('../studio/workbench');
 try{
  const identity={tenant:'live',user:'alice:1'};
  const key=storageKey(identity)!;
  const layoutKey=key.replace('edition.v1','studio.layout.v1');
  expect(key).toBe('sterling.ui.edition.v1:live:alice%3A1');
  get.mockResolvedValue({values:{},initialized:true});
  await startPreferenceSync('alice:1');await flushPreferences();patch.mockClear();
  useEditionStore.getState().clear();
  useEditionStore.getState().bind(identity,false);
  const applied=useEditionStore.getState().apply({...useEditionStore.getState().pref,edition:'studio',tone:'dark',density:'compact'},()=>true);
  expect(applied).toBe('applied');
  await flushPreferences();
  expect(patch).toHaveBeenCalled();
  const sentValues=patch.mock.calls.at(-1)?.[1].values;
  expect(JSON.parse(sentValues[key])).toMatchObject({edition:'studio',tone:'dark',density:'compact'});

  // Cold reload / empty localStorage hydrated from backend preferences:
  localStorage.clear();
  useEditionStore.getState().clear();
  useEditionStore.getState().bind(identity,false);
  expect(useEditionStore.getState().pref.edition).toBe('current');
  get.mockResolvedValue({values:{
   [key]:JSON.stringify({schema:1,edition:'studio',tone:'dark',density:'compact',inspectorWidth:384,pinned:false,revision:2}),
   [layoutKey]:JSON.stringify({schema:1,density:'compact',expandedGroups:{Trading:false,Research:true,System:true}}),
  },initialized:true});
  await startPreferenceSync('alice:1');
  expect(useEditionStore.getState().pref).toMatchObject({edition:'studio',tone:'dark',density:'compact',revision:2});
  expect(useStudioWorkbench.getState().density).toBe('compact');
  expect(useStudioWorkbench.getState().expandedGroups).toEqual({Trading:false,Research:true,System:true});
 }finally{
  useEditionStore.getState().clear();
 }
});
