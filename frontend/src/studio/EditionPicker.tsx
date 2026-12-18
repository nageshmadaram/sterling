import {useEffect,useId,useRef,useState} from 'react';
import {useEditionStore} from './editionStore';
import {applyEdition} from './editionTransition';
import type {Edition,Pref} from './contracts';
import styles from './primitives.module.css';

export function EditionPicker(){
  const {pref,transition,notice,error}=useEditionStore();
  const [selected,setSelected]=useState<Edition>(pref.edition);
  const [undo,setUndo]=useState<Pref|null>(null);
  const [remaining,setRemaining]=useState(8000);
  const [paused,setPaused]=useState(false);
  const selection=useRef<HTMLInputElement>(null);
  const group=useId();
  useEffect(()=>setSelected(pref.edition),[pref.edition]);
  useEffect(()=>{
    if(!undo||paused)return;
    const start=performance.now();
    const timer=setTimeout(()=>setUndo(null),remaining);
    return()=>{clearTimeout(timer);setRemaining(value=>Math.max(0,value-(performance.now()-start)));};
  },[undo,paused]);
  const apply=(next:Pref)=>{
    const prior=pref,result=applyEdition(next);
    if(result==='applied'||result==='session-only'){
      setUndo(prior);setRemaining(8000);
      requestAnimationFrame(()=>selection.current?.focus({preventScroll:true}));
    }
  };
  return <section className={styles.picker} aria-label="UI version settings" data-edition="studio" data-tone={pref.tone==='dark'?'dark':'light'}>
    <fieldset disabled={transition} className={styles.versionField}>
      <legend>UI version</legend>
      <div className={styles.versions}>{(['current','studio'] as const).map(edition=><label key={edition} className={styles.version} data-selected={selected===edition}>
        <span aria-hidden="true" className={styles.miniature} data-preview={edition}><i/><i/><i/></span>
        <strong>{edition==='studio'?'Studio':'Current'}</strong>
        <span>{edition==='studio'?'Focused workspaces, designed around your task.':'Your saved interface, theme and layout.'}</span>
        <input ref={selected===edition?selection:undefined} type="radio" name={`edition-${group}`} value={edition} checked={selected===edition} onChange={()=>setSelected(edition)}/>
      </label>)}</div>
    </fieldset>
    <div className={styles.actions}><button type="button" className={styles.action} disabled={selected===pref.edition||transition} onClick={()=>setSelected(pref.edition)}>Cancel</button><button type="button" className={styles.action} data-kind="primary" disabled={selected===pref.edition||transition} onClick={()=>apply({...pref,edition:selected})}>Apply version</button></div>
    {pref.edition==='studio'&&<div className={styles.settings}><label>Studio palette<select value={pref.tone} onChange={e=>apply({...pref,tone:e.target.value as Pref['tone']})}><option value="light">Light</option><option value="dark">Dark</option><option value="system">System</option></select></label><label>Studio density<select value={pref.density} onChange={e=>apply({...pref,density:e.target.value as Pref['density']})}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></label></div>}
    <p role="status">{error||notice}</p>
    {undo&&<div className={styles.undo} onPointerEnter={()=>setPaused(true)} onPointerLeave={()=>setPaused(false)} onFocus={()=>setPaused(true)} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setPaused(false);}}>UI version updated. <button type="button" className={styles.action} onClick={()=>{const result=applyEdition(undo);if(result==='applied'||result==='session-only')setUndo(null);}}>Undo</button></div>}
  </section>;
}
