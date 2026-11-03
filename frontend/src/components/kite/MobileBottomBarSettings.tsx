import React,{useCallback,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {KiteSheetFrame,useKiteSheetHeight} from './KiteExpandableSheet';
import {useFocusTrap,useScrollLock} from './replay/primitives/useFocusTrap';
import {
  DEFAULT_EXPERIENCE_OPTIONS,MOBILE_BAR_ITEMS,useExperienceOptions,
  type MobileBarId,
} from '../../store/useExperienceOptions';
import {renderIcons8Path} from '../icons8/Icons8Icon';

function Arrow({up}:{up:boolean}){
  return <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
    aria-hidden="true">{renderIcons8Path(up?'move-up':'move-down')}</svg>;
}

export function MobileBottomBarSettings(){
  const options=useExperienceOptions(state=>state.options);
  const update=useExperienceOptions(state=>state.update);
  const visible=options.mobileBarOrder.filter(id=>!options.mobileBarHidden.includes(id));
  const labelById=new Map<MobileBarId,string>(MOBILE_BAR_ITEMS.map(([id,label]):[MobileBarId,string]=>[id,label]));
  const reorder=(id:MobileBarId,direction:-1|1)=>{
    const order=[...options.mobileBarOrder];
    const index=order.indexOf(id),next=index+direction;
    if(index<0||next<0||next>=order.length)return;
    [order[index],order[next]]=[order[next],order[index]];
    update({mobileBarOrder:order});
  };
  const toggle=(id:MobileBarId)=>{
    const hidden=options.mobileBarHidden.includes(id);
    if(!hidden && visible.length<=1)return;
    update({mobileBarHidden:hidden
      ? options.mobileBarHidden.filter(item=>item!==id)
      : [...options.mobileBarHidden,id]});
  };

  return <section className="mobile-bottom-bar-settings" aria-label="Bottom bar preferences"
    style={{width:'100%',minWidth:0,padding:'0 0 8px',boxSizing:'border-box'}}>
    <div style={{display:'flex',justifyContent:'space-between',alignItems:'center',gap:8,padding:'0 3px 8px'}}>
      <div>
        <strong style={{fontSize:12,color:'var(--k-text)'}}>Bottom bar</strong>
        <p style={{margin:'2px 0 0',fontSize:11,color:'var(--k-dim)'}}>Select, reorder and scroll your shortcuts. {visible.length} enabled.</p>
      </div>
      <button type="button" className="mobile-bar-reset" aria-label="Reset mobile bottom bar"
        onClick={()=>update({
          mobileBarOrder:[...DEFAULT_EXPERIENCE_OPTIONS.mobileBarOrder],
          mobileBarHidden:[...DEFAULT_EXPERIENCE_OPTIONS.mobileBarHidden],
          mobilePnlVisible:DEFAULT_EXPERIENCE_OPTIONS.mobilePnlVisible,
        })} style={{minHeight:36,border:"1px solid var(--k-border)",borderRadius:7,background:"var(--k-bg)",color:"var(--k-text)",padding:"0 11px",fontSize:11,cursor:"pointer"}}>Reset</button>
    </div>
    <div role="group" aria-label="Choose and order bottom bar icons"
      style={{display:'grid',gap:5,padding:'1px 3px 4px',minWidth:0}}>
      <label data-testid="mobile-nav-setting-live-pnl" style={{
        display:'flex',alignItems:'center',gap:10,minHeight:48,
        padding:'5px 9px',background:'var(--k-surface-2)',
        color:'var(--k-text)',borderRadius:7,cursor:'pointer',minWidth:0,
      }}>
        <input type="checkbox" checked={options.mobilePnlVisible}
          onChange={event=>update({mobilePnlVisible:event.target.checked})}
          aria-label="Show Live P&L in bottom bar"
          style={{width:18,height:18,accentColor:'var(--k-brand)',flexShrink:0}}/>
        <span style={{display:'flex',flexDirection:'column',minWidth:0,gap:2}}>
          <strong style={{fontSize:12}}>Live P&amp;L</strong>
          <small style={{fontSize:10,color:'var(--k-dim)',lineHeight:1.35}}>
            Pinned bottom-right · width of two icon slots · broker positions
          </small>
        </span>
      </label>
      {options.mobileBarOrder.map((id,index)=>{
        const label=labelById.get(id)??id;
        const checked=!options.mobileBarHidden.includes(id);
        return <div key={id} data-testid={`mobile-nav-setting-${id}`}
          style={{display:'flex',alignItems:'center',gap:8,minHeight:38,padding:'3px 7px',background:'var(--k-surface-2)',borderRadius:7}}>
          <label style={{display:'flex',alignItems:'center',gap:10,flex:1,minWidth:0,fontSize:12,color:'var(--k-text)',cursor:'pointer'}}>
            <input type="checkbox" checked={checked} disabled={checked&&visible.length<=1}
              onChange={()=>toggle(id)} aria-label={`Show ${label} in bottom bar`}
              style={{width:17,height:17,accentColor:'var(--k-brand)',flexShrink:0}}/>
            <span>{label}</span>
          </label>
          <button type="button" className="kw-pane-control" aria-label={`Move ${label} up`}
            title={`Move ${label} up`} disabled={index===0} onClick={()=>reorder(id,-1)}
            style={{minWidth:40,minHeight:40}}><Arrow up/></button>
          <button type="button" className="kw-pane-control" aria-label={`Move ${label} down`}
            title={`Move ${label} down`} disabled={index===options.mobileBarOrder.length-1} onClick={()=>reorder(id,1)}
            style={{minWidth:40,minHeight:40}}><Arrow up={false}/></button>
        </div>;
      })}
    </div>
    <p style={{margin:'6px 4px 0',fontSize:10,color:'var(--k-dim)'}}>The Status arrow is always available. Shortcuts scroll independently when needed; Live P&amp;L stays pinned on the right.</p>
  </section>;
}

/** Status only expands the compact footer. This button next to KITE
 * opens the full shortcut editor in an independently scrolling sheet. */
export function MobileBottomBarSettingsButton(){
  const [open,setOpen]=useState(false);
  const {height,setHeight,reset}=useKiteSheetHeight(72);
  const panelRef=useRef<HTMLElement>(null);
  const close=useCallback(()=>setOpen(false),[]);
  useMobileBackLayer(open,close,'kite-bottom-bar-settings');
  useFocusTrap(panelRef,open,{onEscape:close});
  useScrollLock(open);
  return <>
    <button type="button" className="mobile-bar-settings-trigger"
      data-testid="mobile-bar-settings-trigger"
      aria-label="Bottom bar settings" title="Bottom bar settings"
      aria-haspopup="dialog" aria-expanded={open}
      onClick={()=>{reset();setOpen(true);}}>
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
        strokeLinejoin="round" aria-hidden="true">
        {renderIcons8Path('settings')}
      </svg>
    </button>
    {open && createPortal(
      <KiteSheetFrame ref={panelRef} title="Bottom bar settings"
        label="Mobile bottom bar settings" closeLabel="Close bottom bar settings"
        height={height} onHeightChange={setHeight} onClose={close}>
        <MobileBottomBarSettings/>
      </KiteSheetFrame>,document.body)}
  </>;
}
