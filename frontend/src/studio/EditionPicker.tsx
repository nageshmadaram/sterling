import {hasPendingApiWrites,subscribeApiWriteActivity} from '../utils/api';
import {useEffect,useId,useRef,useState,useSyncExternalStore} from 'react';
import {useEditionStore} from './editionStore';
import {applyEdition} from './editionTransition';
import type {Edition,Pref} from './contracts';
import styles from './primitives.module.css';
import {usePreferenceSync} from '../appearance/preferences';

export function EditionPicker(){
  const {pref,transition,notice,error,undo}=useEditionStore();
  const writing=useSyncExternalStore(subscribeApiWriteActivity,hasPendingApiWrites,()=>false);
  const syncing=usePreferenceSync(s=>s.state==='loading'||s.state==='pending');
  const [selected,setSelected]=useState<Edition>(pref.edition);
  const selection=useRef<HTMLInputElement>(null);
  const group=useId();
  useEffect(()=>setSelected(pref.edition),[pref.edition]);
  useEffect(()=>()=>useEditionStore.setState({undoPaused:false}),[]);
  const apply=(next:Pref)=>{
    const result=applyEdition(next);
    if(result==='applied'||result==='session-only'){
      requestAnimationFrame(()=>selection.current?.focus({preventScroll:true}));
    }
  };
  return <section className={styles.picker} aria-label="UI version settings" data-studio-control="edition-picker" data-edition="studio" data-tone={pref.tone==='dark'?'dark':'light'}>
    <fieldset disabled={transition} className={styles.versionField}>
      <legend>UI version</legend>
      <div className={styles.versions}>{(['current','studio'] as const).map(edition=><label key={edition} className={styles.version} data-version-option data-selected={selected===edition}>
        <span aria-hidden="true" className={styles.miniature} data-preview={edition}><i/><i/><i/></span>
        <strong>{edition==='studio'?'Studio':'Current'}</strong>
        <span>{edition==='studio'?(pref.edition==='studio'?'Minimal workspace design':'Focused workspaces, designed around your task.'):(pref.edition==='studio'?'Your saved interface':'Your saved interface, theme and layout.')}</span>
        <input ref={selected===edition?selection:undefined} type="radio" name={`edition-${group}`} value={edition} checked={selected===edition} onChange={()=>setSelected(edition)}/>
      </label>)}</div>
    </fieldset>
    <div className={styles.actions}><button type="button" className={styles.action} disabled={selected===pref.edition||transition} onClick={()=>setSelected(pref.edition)}>Cancel</button><button type="button" className={styles.action} data-kind="primary" disabled={selected===pref.edition||transition||syncing||writing} onClick={()=>apply({...pref,edition:selected})}>Apply version</button></div>
    {pref.edition==='studio'&&<div className={styles.settings}><label>Studio palette<select disabled={transition||syncing||writing} value={pref.tone} onChange={e=>apply({...pref,tone:e.target.value as Pref['tone']})}><option value="light">Light</option><option value="dark">Dark</option><option value="system">System</option></select></label><label>Studio density<select disabled={transition||syncing||writing} value={pref.density} onChange={e=>apply({...pref,density:e.target.value as Pref['density']})}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></label></div>}
    <p role="status">{syncing?'Saving current preferences…':writing?'Finish the current action first':error||notice}</p>
    {undo&&<div className={styles.undo} onPointerEnter={()=>useEditionStore.setState({undoPaused:true})} onPointerLeave={()=>useEditionStore.setState({undoPaused:false})} onFocus={()=>useEditionStore.setState({undoPaused:true})} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))useEditionStore.setState({undoPaused:false});}}>UI version updated. <button type="button" className={styles.action} onClick={()=>{const result=applyEdition(undo);if(result==='applied'||result==='session-only')useEditionStore.setState({undo:null});}}>Undo</button></div>}
  </section>;
}
