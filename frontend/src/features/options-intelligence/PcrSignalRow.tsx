import type {Card} from './PcrAutomaticScan';
import {BtstSignal} from './BtstSignal';

type RowProps={
 contract:string;expiry:string;time?:number|null;mode:string;state:string;
 entry?:number|null;cap?:number|null;stop?:number|null;target?:number|null;quantity?:number;
};
export function PcrSignalRow({contract,expiry,time,mode,state,entry,cap,stop,target,quantity}:RowProps){
 const date=new Date(expiry+'T00:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'short',timeZone:'UTC'});
 const levels=[['Entry',entry],['Max',cap],['SL',stop],['Target',target]] as const;
 return <article className="pcr-row">
  <header><strong>{contract}</strong><span>{date} expiry</span></header>
  <div>{levels.map(([label,n])=>typeof n==='number'&&Number.isFinite(n)&&n>0?
   <span key={label}>{label} <b>₹{n.toFixed(2)}</b></span>:null)}</div>
  <small>{state} · {mode}{time?<> · <time dateTime={new Date(time).toISOString()}>{new Date(time).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata'})} IST</time></>:null}
   {quantity?<> · Qty {quantity}</>:null}</small>
 </article>;
}

export function PcrDecisionRow({card:c,current=false,reconstructed=false}:{card:Card;current?:boolean;reconstructed?:boolean}){
 if(c.mode==='btst')return <BtstSignal card={c} current={current}/>;
 const dual=c.side==='dual';
 const mode=dual?'Dual · Combined':c.mode==='hero_zero'||c.mode==='directional'?'Expiry':'Intraday';
 return <PcrSignalRow contract={c.underlying+' '+c.strike+' '+(dual?'CE + PE':c.side==='call'?'CE':'PE')}
  expiry={c.expiry} time={c.signal_ms} mode={mode} state={current?'Current research':reconstructed?'Reconstructed':'Saved research'}
  entry={c.entry_reference} cap={c.max_entry} stop={c.planning?.stop_reference} target={c.planning?.target_reference} quantity={c.quantity}/>;
}
