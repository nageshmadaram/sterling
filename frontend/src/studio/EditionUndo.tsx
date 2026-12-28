import {useEffect,useRef} from 'react';
import {useEditionStore} from './editionStore';
import {applyEdition} from './editionTransition';
import styles from './primitives.module.css';

/** The guarded Undo survives closing Appearance and clears with the account owner. */
export function EditionUndo(){
  const {undo,undoPaused,pref}=useEditionStore();
  const remaining=useRef(8000);
  const returnFocus=useRef<HTMLElement|null>(null);
  useEffect(()=>{remaining.current=8000;},[undo]);
  useEffect(()=>{
    if(!undo||undoPaused)return;
    const started=performance.now();
    const timer=setTimeout(()=>useEditionStore.setState({undo:null}),remaining.current);
    return()=>{clearTimeout(timer);remaining.current=Math.max(0,remaining.current-(performance.now()-started));};
  },[undo,undoPaused]);
  if(!undo)return null;
  const pause=(value:boolean)=>useEditionStore.setState({undoPaused:value});
  return <section className="su-edition-undo" data-edition="studio" data-tone={pref.tone==='dark'?'dark':'light'} aria-label="UI version updated"
    onPointerEnter={()=>pause(true)} onPointerLeave={()=>pause(false)} onFocus={event=>{if(event.relatedTarget instanceof HTMLElement&&!event.currentTarget.contains(event.relatedTarget))returnFocus.current=event.relatedTarget;pause(true);}} onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget))pause(false);}}>
    <span>UI version updated.</span><button type="button" className={styles.action} onClick={()=>{const result=applyEdition(undo);if(result==='applied'||result==='session-only'){useEditionStore.setState({undo:null});if(returnFocus.current?.isConnected)returnFocus.current.focus({preventScroll:true});}}}>Undo</button>
  </section>;
}
