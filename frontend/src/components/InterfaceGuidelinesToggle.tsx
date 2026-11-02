import {useId} from 'react';
import {useAppearance} from '../appearance/store';

/** One preference shared by KITE config and every workspace's account settings. */
export function InterfaceGuidelinesToggle() {
  const enabled=useAppearance(s=>s.settings.interfaceGuidelines);
  const update=useAppearance(s=>s.update);
  const description=useId();
  return <div className="interface-guidelines-setting" style={{padding:'12px 0'}}>
    <label style={{display:'flex',alignItems:'center',justifyContent:'space-between',gap:12,minHeight:44,cursor:'pointer'}}>
      <span>Enhanced interface</span>
      <input type="checkbox" role="switch" name="interface-guidelines" aria-label="Enhanced interface"
        aria-describedby={description} checked={enabled} onChange={event=>update({interfaceGuidelines:event.target.checked})}/>
    </label>
    <small id={description} style={{display:'block',lineHeight:1.5}}>Enable the Web Interface Guidelines improvements across Sterling. Your selected theme stays the same.</small>
  </div>;
}
