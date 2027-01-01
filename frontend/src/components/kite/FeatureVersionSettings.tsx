import {useId} from 'react';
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
export function FeatureVersionSettings(){return <section className="feature-version-settings" aria-label="Feature versions"><PcrVersionSelector/></section>;}
