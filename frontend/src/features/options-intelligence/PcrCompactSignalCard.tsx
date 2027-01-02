import type {ReactNode} from 'react';
import {PRICE_ROLE_META} from '../../components/kite/board/signalPriceDisplay';
import {formatChange} from './pcrCardEvidence';
import './pcrSignalWorkspace.css';
export const pcrPrice=(n:number|null|undefined)=>typeof n==='number'&&Number.isFinite(n)?n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2}):'—';
type Props={underlying:string;expiry:string;strike:number|null|undefined;side:'call'|'put'|'dual'|null;
 horizon:'SC'|'IN'|'BTST'|'EX'|'DU';timestamp:number|null|undefined;premium:number|null|undefined;
 change:number|null|undefined;status:string;premiumLabel?:string;children:ReactNode;className?:string};
/** Shared presentation only. Callers retain their account/source admission. */
export function PcrCompactSignalCard({underlying,expiry,strike,side,horizon,timestamp,premium,change,status,premiumLabel,children,className=''}:Props){
 const month=new Date(expiry+'T00:00:00Z').toLocaleString('en-GB',{month:'short',timeZone:'UTC'}).toUpperCase();
 const movement=typeof change==='number'&&Number.isFinite(change)?formatChange(change,true):null;
 const validTime=typeof timestamp==='number'&&Number.isSafeInteger(timestamp)&&timestamp>0;
 const isHistorical=/historical|archived|expired/i.test(status);
 const roleMeta=PRICE_ROLE_META[isHistorical?'REF':'LTP'];
 return <details name="pcr-signal-cards" className={'pcr-signal-card '+className}>
  <summary data-pull-surface="true">
   <div className="pcr-intel-head pcr-intel-contract-head"><strong title={expiry}>{underlying} {month} {strike==null?'—':strike.toLocaleString('en-IN',{maximumFractionDigits:2,useGrouping:false})} <span data-tone={side==='call'?'up':side==='put'?'down':'neutral'}>{side==='call'?'CE':side==='put'?'PE':side==='dual'?'CE + PE':''}</span></strong>
    <span className="pcr-card-time">{horizon} · {validTime?<time dateTime={new Date(timestamp!).toISOString()}>{new Date(timestamp!).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',second:'2-digit'})}</time>:'Time unavailable'}</span></div>
   <div className="pcr-intel-head"><div className="pcr-intel-value"><span className={'pcr-price-role '+(isHistorical?'pcr-price-role--muted':'pcr-price-role--live')} title={roleMeta.hint}>{roleMeta.label}</span><span className="pcr-intel-quote">{pcrPrice(premium)}</span><span data-tone={movement?.tone??'neutral'} title="Observed premium minus entry reference">{movement?.text??'—'}</span>{premiumLabel&&<small className="pcr-card-price-origin">{premiumLabel}</small>}</div>
    <svg className="pcr-intel-chevron" viewBox="0 0 20 20" aria-hidden="true"><path d="m5 7 5 5 5-5" stroke="currentColor" fill="none" strokeWidth="1.65"/></svg></div>
   <small className="pcr-card-status">{status}</small>
  </summary>
  {children}
 </details>;
}
export function PcrCardPlanning({stop,entry,target,observed,pair=false}:{stop:number|null|undefined;entry:number|null|undefined;target:number|null|undefined;observed:number|null|undefined;pair?:boolean}){
 const positive=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)&&v>0;
 const valid=positive(stop)&&positive(entry)&&positive(target)&&stop<entry&&entry<target;
 const at=(v:number)=>valid?Math.min(100,Math.max(0,(v-stop!)/(target!-stop!)*100)):0;
 return <><div className="pcr-intel-levels"><span>{pair?'Pair SL':'SL'} <span data-tone="down">{pcrPrice(stop)}</span></span><span>Entry <span data-tone="entry">{pcrPrice(entry)}</span></span><span>Target <span data-tone="up">{pcrPrice(target)}</span></span></div>
  {valid&&<div className="pcr-intel-track pcr-planning-track" role="img" aria-label="Conditional stop, entry and target scale; marker is observed premium"><div className="pcr-intel-bar"><i data-tone="down" style={{width:at(entry!)+'%'}}/><i data-tone="up" style={{width:100-at(entry!)+'%'}}/></div><span className="pcr-intel-tick" data-tone="entry" data-entry="true" style={{left:at(entry!)+'%'}}/>{positive(observed)&&<span className="pcr-intel-marker" data-observed="true" style={{left:at(observed)+'%'}} title={pcrPrice(observed)}/>}</div>}
 </>;
}
