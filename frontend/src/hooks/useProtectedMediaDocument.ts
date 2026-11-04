import {consumeEarlyStartup} from '../utils/earlyStartup';
import {useEffect,useState} from 'react';
import {api} from '../utils/api';
import {getAccessToken} from '../utils/auth';
// Lets the player document tag its static assets with this release so the
// gateway can serve them immutable (see stamp_release_assets).
const UI_RELEASE=/^[0-9a-f]{40,64}$/.test(String(import.meta.env.VITE_BUILD_SHA||''))?`&ui=${import.meta.env.VITE_BUILD_SHA}`:'';
const warm=new Map<string,{token:string;until:number;promise:Promise<{document_url:string}>}>();
/** Start only after a fresh, granted session check; never cache across users. */
export function prepareMediaAccess(feature:'tv'|'radio'){
 const token=getAccessToken(),prior=warm.get(feature);
 if(prior?.token===token&&prior.until>Date.now())return prior.promise;
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),20000);
 const promise=consumeEarlyStartup<{document_url:string}>(feature).then(early=>early||api.post<{document_url:string}>(`/api/v1/media/${feature}/access`,{},{signal:controller.signal})).finally(()=>clearTimeout(timer));
 const entry={token,until:Date.now()+5000,promise};warm.set(feature,entry);
 void promise.catch(()=>{if(warm.get(feature)===entry)warm.delete(feature);});return promise;
}

/** Finite media-only cookies never authorize private trading APIs. */
export function useProtectedMediaDocument(feature:'tv'|'radio',revision:number){
 const [state,setState]=useState({url:'',error:''});
 useEffect(()=>{
  let alive=true,timer:ReturnType<typeof setTimeout>,active:AbortController|undefined;setState({url:'',error:''});
  const warmed=revision===0?warm.get(feature):undefined;warm.delete(feature);
  async function load(attempt=0){
   const controller=new AbortController();active=controller;
   const timeout=setTimeout(()=>controller.abort(),20000);
   try{const result=await (attempt===0&&warmed?.token===getAccessToken()&&warmed.until>Date.now()?warmed.promise:api.post<{document_url:string}>(`/api/v1/media/${feature}/access`,{},{signal:controller.signal}));
    if(alive&&result.document_url===`/api/v1/media/${feature}/document`)setState({url:`${result.document_url}?load=${revision}${UI_RELEASE}`,error:''});
   }catch(error){if(!alive)return;const failure=error as Error & {status?:number};
    if(![401,403].includes(failure.status||0)&&attempt<4)timer=setTimeout(()=>void load(attempt+1),1000*2**attempt);
    else setState({url:'',error:failure.message||'Player access could not be verified.'});
   }finally{clearTimeout(timeout);}
  }
  void load();return()=>{alive=false;clearTimeout(timer);active?.abort();};
 },[feature,revision]);return state;
}
