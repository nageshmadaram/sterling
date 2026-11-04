import React from 'react';
import {useKiteStatus} from '../../hooks/useKite';
import {useAlertList} from '../../hooks/useAlertCentre';
import {useKiteNotifications} from '../../store/useKiteNotifications';
import {
  recoveryNeedsAttention,safeModeEngaged,useLiveStatus,type LiveStatusResult,
} from '../../hooks/useLiveStatus';
import {renderIcons8Path} from '../icons8/Icons8Icon';

export type FooterHealthTone='success'|'warning'|'error';
export type FooterHealth={tone:FooterHealthTone;reason:string};
type AlertHealth={known:boolean;critical:number;warnings:number;errors:number};

/** Unknown data must never be represented as a green all-clear. */
export function footerHealth(
  kite: {connected?:boolean;transient?:boolean}|null|undefined,
  live: LiveStatusResult|undefined,
  alerts?:AlertHealth,
):FooterHealth {
  const status=live?.available ? live.status : null;
  if(alerts?.critical){
    return {tone:'error',reason:`${alerts.critical} unacknowledged critical alert(s)`};
  }
  if(alerts?.errors){
    return {tone:'error',reason:`${alerts.errors} unacknowledged order error(s)`};
  }
  if(kite?.connected===false && kite.transient!==true){
    return {tone:'error',reason:'Kite session disconnected'};
  }
  if(status && safeModeEngaged(status)===true){
    return {tone:'error',reason:'Safe mode engaged'};
  }
  if(status?.killSwitch===true){
    return {tone:'error',reason:'Kill switch engaged'};
  }
  if(status && recoveryNeedsAttention(status)){
    return {tone:'error',reason:'Recovery requires attention'};
  }
  if(!kite || kite.transient===true || kite.connected!==true){
    return {tone:'warning',reason:'Kite session not verified'};
  }
  if(!status){
    return {tone:'warning',reason:'Trading safety status unavailable'};
  }
  if(safeModeEngaged(status)!==false || status.killSwitch!==false){
    return {tone:'warning',reason:'Trading safeguards not fully verified'};
  }
  if(alerts && (!alerts.known || alerts.warnings>0)){
    return {tone:'warning',reason:alerts.known ? `${alerts.warnings} unacknowledged warning(s)` : 'Alert status unavailable'};
  }
  if(!status.recoveryState){
    return {tone:'warning',reason:'Recovery status unavailable'};
  }
  if(status.liveExecution!==true){
    return {tone:'warning',reason:'New entries disabled or unverified'};
  }
  if(status.exposure.observed!==true || status.exposure.fresh!==true){
    return {tone:'warning',reason:'Broker exposure not verified as fresh'};
  }
  return {tone:'success',reason:'Reported checks healthy; not authorization to trade'};
}

const indicatorColors:Record<FooterHealthTone,string>={
  success:'var(--k-green, #16a34a)',
  warning:'var(--interface-warn-ink, var(--k-orange, #d97706))',
  error:'var(--interface-danger-ink, var(--k-red, #dc2626))',
};

/** Always visible in the mobile tab bar, even when the status footer is hidden. */
export function MobileFooterToggle({expanded,onToggle}:{expanded:boolean;onToggle:()=>void}){
  const kite=useKiteStatus().data;

  const live=useLiveStatus().data;
  const alerts=useAlertList();
  const orderErrors=useKiteNotifications(state=>state.items.filter(item=>item.kind==='error'||item.kind==='rejected').length);
  const health=footerHealth(kite,live,{
    known:!!alerts.data&&!alerts.isError&&Array.isArray(alerts.data.items),
    critical:alerts.data?.critical_unacknowledged??0,
    warnings:Array.isArray(alerts.data?.items)
      ? alerts.data.items.filter(item=>!item.acknowledged&&item.severity==='WARNING').length : 0,
    errors:orderErrors,
  });
  const color=indicatorColors[health.tone];
  return (
    <button type="button" className="mobile-footer-toggle" data-testid="mobile-footer-toggle"
      data-health={health.tone} onClick={onToggle}
      aria-label={`${expanded?'Hide':'Show'} status`} aria-description={health.reason}
      title={health.reason} aria-controls="sterling-mobile-footer" aria-expanded={expanded}
      style={{position:'relative',flexShrink:0,color:'var(--k-text)'}}>
      <span aria-hidden="true" style={{display:'inline-flex',transform:expanded?'rotate(180deg)':'none',transition:'transform .16s'}}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          {renderIcons8Path('move-down')}
        </svg>
      </span>
      <span aria-hidden="true" className="mobile-footer-health-dot"
        style={{position:'absolute',right:13,top:5,width:9,height:9,
          borderRadius:'50%',background:color,border:'1.5px solid var(--k-bg)',
          boxShadow:`0 0 0 1px ${color}`}} />
      <span aria-hidden="true">Status</span>
    </button>
  );
}
