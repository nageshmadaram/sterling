import {useObservedLevels} from './PcrLiveLevels';
import {PcrLevels} from './PcrLevels';
import type {Card} from './PcrAutomaticScan';
import {BtstSignal} from './BtstSignal';

type RowProps={
 contract:string;expiry:string;time?:number|null;mode:string;state:string;
 ltp?:number|null;historical?:boolean;hit?:"sl"|"target";entry?:number|null;cap?:number|null;stop?:number|null;target?:number|null;quantity?:number;
};
export function PcrSignalRow({contract,expiry,time,mode,state,entry,cap,stop,target,quantity,hit,ltp,historical}:RowProps){
 const date=new Date(expiry+'T00:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'short',timeZone:'UTC'});
 return <article className="pcr-row">
  <header><strong>{contract}</strong><span>{date} expiry</span></header>
  <PcrLevels {...{entry,ltp,stop,target,cap,hit,historical}}/>
  <small>{state} · {mode}{time?<> · <time dateTime={new Date(time).toISOString()}>{new Date(time).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata'})} IST</time></>:null}
   {quantity?<> · Qty {quantity}</>:null}</small>
 </article>;
}

export function PcrDecisionRow({card:c,current=false,reconstructed=false,hit}:{card:Card;hit?:'sl'|'target';current?:boolean;reconstructed?:boolean}){
 const live=useObservedLevels(c.exchange,c.symbol,c.signal_ms,c.dynamic_levels);
 if(c.mode==='btst')return <BtstSignal hit={hit} card={c} current={current}/>;
 const dual=c.side==='dual';
 const mode=dual?'Dual · Combined':c.mode==='hero_zero'||c.mode==='directional'?'Expiry':'Intraday';
 return <PcrSignalRow contract={c.underlying+' '+c.strike+' '+(dual?'CE + PE':c.side==='call'?'CE':'PE')}
  expiry={c.expiry} time={c.signal_ms} mode={mode} state={current?'Current research':reconstructed?'Reconstructed':'Saved research'}
  ltp={live.price??c.ltp} hit={hit} historical={!current&&!live.price} entry={c.entry_reference} cap={c.max_entry} stop={(c.dynamic_levels===undefined?c.planning:c.dynamic_levels)?.stop_reference} target={(c.dynamic_levels===undefined?c.planning:c.dynamic_levels)?.target_reference} quantity={c.quantity}/>;
}
