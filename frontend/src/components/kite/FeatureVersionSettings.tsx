import {useEffect,useId,useRef,useState} from 'react';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import './featureVersionSettings.css';

export function PcrVersionSelector({compact=false}:{compact?:boolean}={}){
  const id=useId();
  const version=useExperienceOptions(s=>s.options.pcrVersion);
  const update=useExperienceOptions(s=>s.update);
  return <div className="pcr-version-selector">
    <div className="pcr-version-row"><label htmlFor={id}>PCR</label>
      <select id={id} aria-label="PCR version" aria-describedby={compact?undefined:id+'-note'} value={version} onChange={event=>update({pcrVersion:event.target.value==='extended'?'extended':'default'})}>
        <option value="default">Default PCR</option><option value="extended">Extended PCR</option>
      </select>
    </div>
    {!compact&&<p id={id+'-note'}>Default PCR: original put-call ratio and open-interest view. Extended PCR: six-principle options strategy, advanced positioning and CE/PE research signals. This only switches the displayed workspace.</p>}
  </div>;
}
export function PcrVersionToggle(){
  const version=useExperienceOptions(s=>s.options.pcrVersion);
  const update=useExperienceOptions(s=>s.update);
  return <div className="pcr-version-toggle" role="group" aria-label="PCR version">
    <button type="button" aria-pressed={version==='default'} onClick={()=>update({pcrVersion:'default'})}>Default</button>
    <button type="button" aria-pressed={version==='extended'} onClick={()=>update({pcrVersion:'extended'})}>Extended</button>
  </div>;
}
export function PcrVersionSwitcher(){
  const version=useExperienceOptions(s=>s.options.pcrVersion);
  const update=useExperienceOptions(s=>s.update);
  const [open,setOpen]=useState(false);
  const ref=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    if(!open)return;
    const onDown=(e:PointerEvent)=>{if(!ref.current?.contains(e.target as Node))setOpen(false);};
    const onKey=(e:KeyboardEvent)=>{if(e.key==='Escape')setOpen(false);};
    document.addEventListener('pointerdown',onDown);
    document.addEventListener('keydown',onKey);
    return()=>{document.removeEventListener('pointerdown',onDown);document.removeEventListener('keydown',onKey);};
  },[open]);
  const pick=(next:'default'|'extended')=>{update({pcrVersion:next});setOpen(false);};
  return <div className="pcr-switcher" ref={ref}>
    <button type="button" className="pcr-switcher-trigger" aria-haspopup="menu" aria-expanded={open} aria-label="PCR version" onClick={()=>setOpen(v=>!v)}>
      <span>{version==='extended'?'Extended':'Default'}</span>
      <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="m3 4.5 3 3 3-3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/></svg>
    </button>
    {open&&<div className="pcr-switcher-menu" role="menu" aria-label="Choose PCR version">
      {([['default','Default'],['extended','Extended']] as const).map(([val,label])=>(
        <button key={val} type="button" role="menuitemradio" aria-checked={version===val} onClick={()=>pick(val)}>
          <span>{label}</span>{version===val&&<span className="pcr-switcher-dot" aria-hidden="true"/>}
        </button>
      ))}
    </div>}
  </div>;
}
export function FeatureVersionSettings(){return <section className="feature-version-settings" aria-label="Feature versions"><PcrVersionSelector/></section>;}
