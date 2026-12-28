import {EditionUndo} from './EditionUndo';
import {Component,useEffect,useLayoutEffect,useRef,type ReactNode} from 'react';
import {useEditionStore,storageKey} from './editionStore';
import {applyEdition} from './editionTransition';
import type {Identity} from './contracts';
import './tokens.css';
import './motion.css';

export function EditionOwner({identity,dark=false}:{identity:Identity|null;dark?:boolean}) {
  useLayoutEffect(()=>{useEditionStore.getState().bind(identity,dark);},[identity?.user,identity?.tenant]);
  useEffect(()=>{
    const storage=(event:StorageEvent)=>{
      if(event.key!==storageKey(useEditionStore.getState().identity)||!event.newValue)return;
      try{useEditionStore.getState().offer(JSON.parse(event.newValue));}catch{/* Ignore malformed other-tab data. */}
    };
    const clear=()=>useEditionStore.getState().clear();
    window.addEventListener('storage',storage);window.addEventListener('sterling:auth-expired',clear);window.addEventListener('sterling-edition-logout',clear);
    return()=>{window.removeEventListener('storage',storage);window.removeEventListener('sterling:auth-expired',clear);window.removeEventListener('sterling-edition-logout',clear);};
  },[]);
  return null;
}
/** One stable presentation boundary. No router/provider/player edition keys. */
export class StudioBoundary extends Component<{children:ReactNode},{failed:boolean}> {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  componentDidCatch(error:Error){
    if(useEditionStore.getState().pref.edition!=='studio')throw error;
    useEditionStore.getState().rollback();
    this.setState({failed:false});
  }
  render(){return this.state.failed?null:this.props.children;}
}
export function EditionNotices(){
  const {error,remote,notice}=useEditionStore();
  return <><EditionUndo/>{error&&<div role="alert">{error}</div>}{remote&&<div role="status">UI version changed in another tab. <button type="button" onClick={()=>applyEdition(remote)}>Apply other tab’s version</button><button type="button" onClick={()=>useEditionStore.setState({remote:null})}>Keep this version</button></div>}<span className="su-announcement" role="status" aria-live="polite">{notice}</span></>;
}
export function useStudioTone(){
  const tone=useEditionStore(s=>s.pref.tone);
  const system=useRef(typeof matchMedia==='function'?matchMedia('(prefers-color-scheme: dark)').matches:false);
  // Subscribe through the edition store without modifying the persisted choice.
  const [,force]=useStateCounter();
  useEffect(()=>{const q=window.matchMedia?.('(prefers-color-scheme: dark)');if(!q)return;const change=()=>{system.current=q.matches;force();};q.addEventListener('change',change);return()=>q.removeEventListener('change',change);},[]);
  return tone==='system'?(system.current?'dark':'light'):tone;
}
import {useReducer} from 'react';
function useStateCounter(){return useReducer((n:number)=>n+1,0);}
