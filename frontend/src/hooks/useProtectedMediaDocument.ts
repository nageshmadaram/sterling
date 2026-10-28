import {useEffect,useState} from 'react';
import {api} from '../utils/api';
/** Finite media-only cookies never authorize private trading APIs. */
export function useProtectedMediaDocument(feature:'tv'|'radio',revision:number){
 const [state,setState]=useState({url:'',error:''});
 useEffect(()=>{
  let alive=true,timer:ReturnType<typeof setTimeout>,active:AbortController|undefined;setState({url:'',error:''});
  async function load(attempt=0){
   const controller=new AbortController();active=controller;
   const timeout=setTimeout(()=>controller.abort(),20000);
   try{const result=await api.post<{document_url:string}>(`/api/v1/media/${feature}/access`,{},{signal:controller.signal});
    if(alive&&result.document_url===`/api/v1/media/${feature}/document`)setState({url:`${result.document_url}?load=${revision}`,error:''});
   }catch(error){if(!alive)return;const failure=error as Error & {status?:number};
    if(![401,403].includes(failure.status||0)&&attempt<4)timer=setTimeout(()=>void load(attempt+1),1000*2**attempt);
    else setState({url:'',error:failure.message||'Player access could not be verified.'});
   }finally{clearTimeout(timeout);}
  }
  void load();return()=>{alive=false;clearTimeout(timer);active?.abort();};
 },[feature,revision]);return state;
}
