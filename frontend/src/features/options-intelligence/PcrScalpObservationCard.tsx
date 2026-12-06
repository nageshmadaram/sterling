import type {ReactNode} from 'react';
import {readScalpObservation,type ScalpSignal} from './pcrScalpObservation';
import {formatChange} from './pcrCardEvidence';
import './pcrSignalWorkspace.css';

const fmt=(n:number|null|undefined)=>n==null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:2});
const price=(n:number|null|undefined)=>n==null?'—':n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
function Change({value}:{value:number}){
 const x=formatChange(value,true);
 return <span data-tone={x.tone}>{x.text}</span>;
}
type Props={underlying:string;symbol:string;expiry:string;side:'call'|'put';strike?:number;signal:ScalpSignal|null;
 statusText:string;children:ReactNode;comfy?:boolean};
export function PcrScalpObservationCard({underlying,symbol,expiry,side,strike,signal:s,statusText,children,comfy=false}:Props){
 const e=readScalpObservation(s),month=new Date(expiry+'T00:00:00Z').toLocaleString('en-GB',{month:'short',timeZone:'UTC'}).toUpperCase();
 return <details className={'pcr-signal-card pcr-scalp-card'+(comfy?' pcr-lifecycle-comfy':'')}>
  <summary>
   <div className="pcr-intel-head pcr-intel-contract-head"><strong title={symbol}>{underlying} {month} {strike===undefined?'':fmt(strike)} <span data-tone={side==='call'?'up':'down'}>{side==='call'?'CE':'PE'}</span></strong>
    <span>SC {s&&<>· <time dateTime={new Date(s.callback_ms).toISOString()}>{new Date(s.callback_ms).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',second:'2-digit'})}</time></>}</span></div>
   <small>{symbol}</small>
   <div className="pcr-intel-head"><div className="pcr-intel-value"><span className="pcr-intel-quote" title="Observed decision bid">{price(s?.bid)}</span>{s&&e&&<Change value={s.bid-e.prior_bid}/>}<span>Decision bid</span></div>
    <svg className="pcr-intel-chevron" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 7 5 5 5-5" stroke="currentColor" fill="none" strokeWidth="1.65"/></svg></div>
   <small>{statusText} · Captured research, not live entry</small>
  </summary>
  <div className="pcr-intel-levels"><span>Entry reference <span data-tone="entry">{price(e?.entry_reference)}</span></span><span>Entry cap {price(s?.entry_cap)}</span><span>Qty {fmt(s?.quantity)}</span></div>
  {s&&<div className="pcr-intelligence">
   <section className="pcr-intel-section" aria-label="Scalp market intelligence"><div className="pcr-intel-head"><h3>Market Intelligence</h3><span className="pcr-intel-direction" data-tone="neutral" title="No independently confirmed PCR direction"><svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h14m-4-4 4 4-4 4M17 14H3m4-4-4 4 4 4"/></svg>ND</span></div>
    <div className="pcr-intel-two">
     <div className="pcr-intel-cell"><span>Stock Price</span><div className="pcr-intel-value">{price(s.spot)} {e&&<Change value={s.spot-e.prior_spot}/>}</div></div>
     <div className="pcr-intel-cell"><span>Decision Ask</span><div className="pcr-intel-value">{price(s.ask)} {e&&<Change value={s.ask-e.prior_ask}/>}</div></div>
    </div>
    <p className="pcr-intel-note">{e?'Changes are from the previous aligned decision tick, not the latest market quote.':'Previous decision observation unavailable.'}</p>
   </section>
   <section className="pcr-intel-section" aria-label="Scalp momentum"><div className="pcr-intel-head"><h3>Depth &amp; Momentum</h3></div>
    <div className="pcr-intel-two">
     <div className="pcr-intel-cell"><span>Top-of-book spread</span><div className="pcr-intel-value">{price(s.ask-s.bid)}</div></div>
     <div className="pcr-intel-cell"><span>Sell VWAP velocity</span><div className="pcr-intel-value">{e?fmt(e.sell_vwap_velocity)+' pts/s':'Unavailable'}</div></div>
     <div className="pcr-intel-cell"><span>Sell VWAP acceleration</span><div className="pcr-intel-value">{e?fmt(e.sell_vwap_acceleration)+' pts/s²':'Unavailable'}</div></div>
     <div className="pcr-intel-cell"><span>Callback interval</span><div className="pcr-intel-value">{e?fmt(s.callback_ms-e.prior_callback_ms)+' ms':'Unavailable'}</div></div>
    </div>
    <p className="pcr-intel-note">VWAP measurements refer to full-quantity displayed sell execution depth; not actual fills. PCR, OI, IV and chain price levels are unavailable for this capture.</p>
   </section>
  </div>}
  {children}
  <p className="pcr-intel-foot">Expiry {expiry} · {s?'Observed at '+new Date(s.source_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST · ':''}No actual execution or current quote.</p>
 </details>;
}
