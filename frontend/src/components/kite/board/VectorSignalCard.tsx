import React from 'react';
import './ApexBoard.css';
import {SignalPriceBoard} from './SignalPriceBoard';

export type VectorSignalView = {
  signalId:string; accountScope:string; underlying:string;
  asset:'STOCK'|'INDEX'; contract:string; strike:number; expiry:string;
  side:'CE'|'PE'; horizon:'INTRADAY'|'BURST'|'SWING'|'BTST';
  setup:string; timestampMs:number; entryDeadlineMs:number; entryAsk:number;
  underlyingAtSignal:number; underlyingStop:number;
  status:'ENTRY'|'TRACKING'|'EXIT'|'UNCONFIRMED';
  quote?:{observedAtMs:number; bid:number; underlying:number};
  exitReason?:string; exitBid?:number;
  researchOnly?:boolean; lastObservedBid?:number|null; lastObservedUnderlying?:number|null;
  lastObservationMs?:number; lastDirective?:string; lastHoldingDate?:string|null; remainingLots?:number;
};
const positive=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>0;
const fmt=(x:unknown)=>positive(x)?x.toFixed(2):undefined;
const stamp=(ms:number)=>Number.isFinite(ms)&&Number.isFinite(new Date(ms).getTime())
  ?new Date(ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false})+' IST':'—';

/** Presentational only. A parent must obtain authenticated, scoped signals.
 * Quote freshness comes from a verified server clock, not the device clock.
 * No order controls, fixed Apex targets, or invented option stop prices.
 */
export function VectorSignalCard({signal:s,accountScope,serverNowMs,maxQuoteAgeMs}:{
  signal:VectorSignalView;accountScope:string;serverNowMs:number;maxQuoteAgeMs:number;
}){
  if(!accountScope||s.accountScope!==accountScope)return null;
  const q=s.quote;
  const fresh=!!q&&Number.isFinite(serverNowMs)&&positive(maxQuoteAgeMs)&&
    Number.isFinite(q.observedAtMs)&&q.observedAtMs>=s.timestampMs&&
    q.observedAtMs<=serverNowMs&&serverNowMs-q.observedAtMs<=maxQuoteAgeMs&&
    positive(q.bid)&&positive(q.underlying);
  const current=s.status==='EXIT'?s.exitBid:s.researchOnly?s.lastObservedBid:fresh?q?.bid:undefined;
  const delta=positive(current)&&positive(s.entryAsk)?current-s.entryAsk:null;
  const move=delta==null?null:{points:(delta>0?'+':'')+delta.toFixed(2),
    tone:delta>0?'up':delta<0?'down':'flat'};
  const entryOpen=!s.researchOnly&&s.status==='ENTRY'&&fresh&&Number.isFinite(s.entryDeadlineMs)&&s.entryDeadlineMs>s.timestampMs&&serverNowMs<s.entryDeadlineMs;
  const status=s.researchOnly?(s.status==='EXIT'?'Research closed':s.lastDirective==='PARTIAL'?'Research partial exit':'Research reference'):s.status==='EXIT'?'SELL TO CLOSE':entryOpen?'BUY '+s.side:
    s.status==='ENTRY'?(Number.isFinite(s.entryDeadlineMs)&&serverNowMs>=s.entryDeadlineMs?'Entry expired':'Entry unconfirmed'):s.status==='TRACKING'?'Tracking':'Unconfirmed';
  return <article className="apx-card" aria-label={s.contract} data-entry-window={entryOpen}>
    <div className="apx-card-top">
      <div className="apx-contract apx-contract-title"><strong>{s.underlying} <span>{s.strike}</span> <span className="apx-side" data-side={s.side}>{s.side}</span></strong> <span className="apx-muted">{s.expiry}</span></div>
      <div className="apx-card-status"><time className="apx-signal-time" aria-label="Signal generated at">{stamp(s.timestampMs)}</time></div>
    </div>
    <SignalPriceBoard label="Entry and observed prices" entry={fmt(s.entryAsk)}
      optionLabel={s.status==='EXIT'?'Exit bid':s.researchOnly?'Last observed bid':'Current bid'} option={fmt(current)}
      underlyingLabel={s.researchOnly?'Last observed underlying':'Underlying'} underlying={s.researchOnly?fmt(s.lastObservedUnderlying):fresh?fmt(q?.underlying):undefined} move={move}/>
    <details className="apx-signal-details">
      <summary><span className="apx-summary-state"><span className="apx-status" data-tone={entryOpen?'good':s.status==='UNCONFIRMED'?'warn':'neutral'}>{status}</span><span className="apx-muted">{s.horizon} · {s.setup}</span></span><span className="apx-details-label">Details<span aria-hidden="true" className="apx-disclosure-chevron"/></span></summary>
      <div className="apx-expanded-content">
        {s.researchOnly?<p className="apx-quote-note">Research reference only · not a live entry or fill.{s.lastObservationMs?` Last observation ${stamp(s.lastObservationMs)}.`:''}</p>:!fresh&&s.status!=='EXIT'&&<p className="apx-quote-note">Fresh paired quote unavailable.</p>}
        <dl className="apx-fields">
          <div className="apx-field"><dt>Contract</dt><dd>{s.contract}</dd></div>
          <div className="apx-field"><dt>Expiry</dt><dd>{s.expiry}</dd></div>
          <div className="apx-field"><dt>Underlying at signal</dt><dd>{fmt(s.underlyingAtSignal)??'—'}</dd></div>
          <div className="apx-field"><dt>Underlying invalidation</dt><dd>{fmt(s.underlyingStop)??'—'}</dd></div>
          {s.lastHoldingDate&&<div className="apx-field"><dt>Last holding date</dt><dd>{s.lastHoldingDate}</dd></div>}
          {typeof s.remainingLots==='number'&&<div className="apx-field"><dt>Remaining reference lots</dt><dd>{s.remainingLots}</dd></div>}
          {s.exitReason&&<div className="apx-field"><dt>Exit reason</dt><dd>{s.exitReason}</dd></div>}
        </dl>
      </div>
    </details>
  </article>;
}
