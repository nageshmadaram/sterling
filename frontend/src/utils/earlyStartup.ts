import {API_BASE_URL,getAccessToken} from './auth';
type EarlyBatch={token:string;started:number;userId?:string;session:Promise<unknown>;preferences?:Promise<unknown>;radio?:Promise<unknown>;tv?:Promise<unknown>;used:Record<string,boolean>};
declare global{interface Window{__sterlingEarlyStartup?:EarlyBatch}}
/** Consume only same-user responses fetched after the server verified /auth/me.
 * A failed/expired early request falls back to the normal refresh/retry client. */
export async function consumeEarlyStartup<T>(field:'session'|'preferences'|'radio'|'tv',userId?:string):Promise<T|undefined>{
 const batch=window.__sterlingEarlyStartup;
 if(!batch||Date.now()-batch.started>10000||API_BASE_URL||batch.token!==getAccessToken())return;
 await batch.session;
 if(batch.token!==getAccessToken()||(userId&&batch.userId!==userId)||batch.used[field])return;
 batch.used[field]=true;
 return await batch[field] as T|undefined;
}
