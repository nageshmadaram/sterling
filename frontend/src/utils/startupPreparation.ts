import {consumeEarlyStartup} from './earlyStartup';
import type {QueryClient} from '@tanstack/react-query';
import {api} from './api';
import {startPreferenceSync,stopPreferenceSync} from '../appearance/preferences';
import {prepareMediaAccess} from '../hooks/useProtectedMediaDocument';
import type {SessionPolicy} from '../pages/WorkspaceRouter';
import type {ConfigurationCapabilities} from '../hooks/useConfigurationCapabilities';
let preferences:{uid:string;promise:Promise<void>}|undefined;
export function prepareStartupPreferences(uid:string){
 if(preferences?.uid===uid)return preferences.promise;
 const promise=startPreferenceSync(uid,async()=>await consumeEarlyStartup<{values:Record<string,string|null>;initialized:boolean}>('preferences',uid)||api.get('/api/v1/auth/preferences'));preferences={uid,promise};
 void promise.catch(()=>{if(preferences?.promise===promise)preferences=undefined;});
 return promise;
}
export function clearStartupPreparation(){preferences=undefined;stopPreferenceSync();}
export function preloadDestination(){
 const path=location.pathname;
 const load=path==='/kite'?import('../pages/KiteRuntime'):path==='/radio'||path==='/tv'?import('../pages/MediaWorkspace'):path==='/administration'?import('../pages/Administration'):null;
 void load?.catch(()=>{});
}
export function prepareVerifiedStartup(qc:QueryClient,session:SessionPolicy){
 // Never seed from a JWT claim or local cache: this is the fresh /auth/me reply.
 if(!session.user_id||!session.features||typeof session.administrator!=='boolean')return;
 qc.setQueryData(['sterling-session-policy'],session);
 void prepareStartupPreferences(session.user_id).catch(()=>{});
 const feature=location.pathname.slice(1);
 if ((feature === 'radio' || feature === 'tv') && session.features[feature] && session.visibility?.[feature] !== false) {
  void prepareMediaAccess(feature).catch(() => {});
 }
 if(session.administrator && (feature === 'administration' || feature === '')){
  void import('../pages/Administration').catch(()=>{});
  void qc.prefetchQuery({queryKey:['sterling-configuration-capabilities'],queryFn:({signal})=>api.get<ConfigurationCapabilities>('/api/v1/settings/capabilities',{signal}),staleTime:5000});
  void qc.prefetchQuery({queryKey:['admin-directory'],queryFn:({signal})=>api.get('/api/v1/admin/directory',{signal}),staleTime:5000});
  void qc.prefetchQuery({queryKey:['admin-access-requests'],queryFn:({signal})=>api.get('/api/v1/admin/access-requests',{signal}),staleTime:5000});
 }
}
