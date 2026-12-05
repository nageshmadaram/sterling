import {useId} from 'react';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import './featureVersionSettings.css';

export function PcrVersionSelector(){
  const id=useId();
  const version=useExperienceOptions(s=>s.options.pcrVersion);
  const update=useExperienceOptions(s=>s.update);
  return <div className="pcr-version-selector">
    <div className="pcr-version-row"><label htmlFor={id}>PCR</label>
      <select id={id} aria-label="PCR version" aria-describedby={id+'-note'} value={version} onChange={event=>update({pcrVersion:event.target.value==='extended'?'extended':'default'})}>
        <option value="default">Default PCR</option><option value="extended">Extended PCR</option>
      </select>
    </div>
    <p id={id+'-note'}>Default PCR: original put-call ratio and open-interest view. Extended PCR: six-principle options strategy, advanced positioning and CE/PE research signals. This only switches the displayed workspace.</p>
  </div>;
}
export function FeatureVersionSettings(){return <section className="feature-version-settings" aria-label="Feature versions"><PcrVersionSelector/></section>;}
