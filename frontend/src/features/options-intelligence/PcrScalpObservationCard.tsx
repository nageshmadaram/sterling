import type {ReactNode} from 'react';
import {readScalpObservation,type ScalpSignal} from './pcrScalpObservation';
import {PcrCompactSignalCard,PcrCardPlanning} from './PcrCompactSignalCard';
import {PcrSignalIntelligence} from './PcrSignalIntelligence';
import './pcrSignalWorkspace.css';

const fmt=(n:number|null|undefined)=>n==null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:2});
type Props={underlying:string;symbol:string;expiry:string;side:'call'|'put';strike?:number;signal:ScalpSignal|null;
 statusText:string;children:ReactNode;comfy?:boolean};
export function PcrScalpObservationCard({underlying,symbol,expiry,side,strike,signal:s,statusText,children,comfy=false}:Props){
 const e=readScalpObservation(s);
 return <PcrCompactSignalCard underlying={underlying} expiry={expiry} strike={strike} side={side} horizon="SC"
  timestamp={s?.callback_ms} premium={s?.bid} change={s&&e?s.bid-e.entry_reference:null} premiumLabel="Decision bid"
  status={statusText+' · Captured research'} className={'pcr-scalp-card'+(comfy?' pcr-lifecycle-comfy':'')}>
  <PcrCardPlanning stop={null} entry={e?.entry_reference} target={null} observed={s?.bid}/>
  <p className="pcr-intel-note">Entry cap {fmt(s?.entry_cap)} · Qty {fmt(s?.quantity)}</p>
  <PcrSignalIntelligence card={null} partial={s?{spot:s.spot,spot_change:e?s.spot-e.prior_spot:null,
   premium_change:e?s.bid-e.prior_bid:null,side,premiumLabel:'Decision bid change'}:undefined}/>
  {s&&<div className="pcr-intelligence">
   <section className="pcr-intel-section" aria-label="Scalp momentum"><div className="pcr-intel-head"><h3>Depth &amp; Momentum</h3></div>
    <div className="pcr-intel-two">
     <div className="pcr-intel-cell"><span>Top-of-book spread</span><div className="pcr-intel-value">{fmt(s.ask-s.bid)}</div></div>
     <div className="pcr-intel-cell"><span>Sell VWAP velocity</span><div className="pcr-intel-value">{e?fmt(e.sell_vwap_velocity)+' pts/s':'Unavailable'}</div></div>
     <div className="pcr-intel-cell"><span>Sell VWAP acceleration</span><div className="pcr-intel-value">{e?fmt(e.sell_vwap_acceleration)+' pts/s²':'Unavailable'}</div></div>
     <div className="pcr-intel-cell"><span>Callback interval</span><div className="pcr-intel-value">{e?fmt(s.callback_ms-e.prior_callback_ms)+' ms':'Unavailable'}</div></div>
    </div>
    <p className="pcr-intel-note">VWAP measurements refer to full-quantity displayed sell execution depth; not actual fills. PCR, OI, IV and chain price levels are unavailable for this capture.</p>
   </section>
  </div>}
  {children}
  <p className="pcr-intel-foot">{symbol} · Expiry {expiry} · {s?'Observed at '+new Date(s.source_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST · ':''}No actual execution or current quote.</p>
 </PcrCompactSignalCard>;
}
