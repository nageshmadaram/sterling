import {useObservedLevels} from './PcrLiveLevels';
import {PcrLevels} from './PcrLevels';
import type {Card} from './PcrAutomaticScan';

export function BtstSignal({card:c,current=false,hit}:{card:Card;hit?:'sl'|'target';current?:boolean}){
 const live=useObservedLevels(c.exchange,c.symbol,c.signal_ms,c.dynamic_levels);
 const time=new Date(c.signal_ms).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'});
 const expiry=new Date(c.expiry+'T00:00:00Z').toLocaleDateString('en-IN',{timeZone:'Asia/Kolkata',day:'numeric',month:'short'});
 return <article className="pcr-btst">
  <div><strong>{c.underlying} {c.strike} {c.side==='call'?'CE':'PE'}</strong><span>{expiry} expiry</span></div>
  <PcrLevels entry={c.entry_reference} cap={c.max_entry} ltp={live.price??c.ltp} hit={hit} historical={!current&&!live.price}
    stop={c.dynamic_levels?.stop_reference} target={(c.dynamic_levels===undefined?c.planning:c.dynamic_levels)?.target_reference}/>
  <small>{current?'Research':'Saved research'} · BTST · {time} IST · Qty {c.quantity}</small>
  {c.overnight_coverage==='partial'&&<strong className="pcr-btst-warning">Overnight events unverified</strong>}
 </article>;
}
