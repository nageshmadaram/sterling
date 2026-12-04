export type CurrentLifecycle={
 version:'pcr-foreground-lifecycle-v1';state:'watching'|'sampled_holding'|'missed'|'invalidated'|'incomplete'|'sampled_closed';reason:string;
 underlying:string;exchange:string;expiry:string;strike:number;side:'call'|'put'|'dual';symbol:string;quantity:number;
 decision_ms:number;quote_ms:number;available_ms:number;spot_at_signal:number;spot:number;
 entry_reference:number;max_entry:number;displayed_buy_vwap:number;displayed_sell_vwap:number;
 entry_ms:number|null;exit_ms:number|null;entry_debit:number|null;exit_credit:number|null;sampled_net_pnl:number|null;
 last_mark_net_pnl:number|null;mfe_rupees:number|null;mae_rupees:number|null;
 stop_reference:number|null;target_reference:number|null;trail_reference:number|null;
 actual_net_pnl:null;qualified:false;live_entry_authorized:false;atomic_fill_verified:false;receipt_causality_verified:false;
 events:{state:string;available_ms:number}[];
};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const pos=(x:unknown):x is number=>finite(x)&&x>0;
const stamp=(x:unknown):x is number=>pos(x)&&Number.isSafeInteger(x)&&x<=4102444800000;
const states=['watching','sampled_holding','missed','invalidated','incomplete','sampled_closed'];
export function validCurrentLifecycle(x:CurrentLifecycle,scope:{underlying:string;exchange:string;expiry:string},now:number){
 try{
  if(x.version!=='pcr-foreground-lifecycle-v1'||!states.includes(x.state)||typeof x.reason!=='string'||!x.reason||
    x.underlying!==scope.underlying||x.exchange!==scope.exchange||x.expiry!==scope.expiry||
    !['call','put','dual'].includes(x.side)||typeof x.symbol!=='string'||!x.symbol||
    ![x.strike,x.quantity,x.spot_at_signal,x.spot,x.entry_reference,x.max_entry,x.displayed_buy_vwap,x.displayed_sell_vwap].every(pos)||
    !Number.isSafeInteger(x.quantity)||x.displayed_buy_vwap<x.displayed_sell_vwap||
    ![x.decision_ms,x.quote_ms,x.available_ms].every(stamp)||x.quote_ms>x.available_ms||x.decision_ms>now||x.available_ms>now||
    x.actual_net_pnl!==null||x.qualified!==false||x.live_entry_authorized!==false||x.atomic_fill_verified!==false||x.receipt_causality_verified!==false||
    ![x.sampled_net_pnl,x.last_mark_net_pnl,x.mfe_rupees,x.mae_rupees].every(v=>v===null||finite(v))||
    ![x.entry_debit,x.exit_credit,x.stop_reference,x.target_reference,x.trail_reference].every(v=>v===null||pos(v))||
    !Array.isArray(x.events)||x.events.length<1||x.events.length>8||
    !x.events.every((e,i)=>e&&states.includes(e.state)&&stamp(e.available_ms)&&e.available_ms<=now&&
      (i===0?e.state==='watching'&&e.available_ms===x.decision_ms:e.available_ms>=x.events[i-1].available_ms))||
    x.events[x.events.length-1].state!==x.state)return false;
  if((x.entry_ms===null)!==(x.entry_debit===null)||(x.entry_ms!==null&&(!stamp(x.entry_ms)||x.entry_ms<=x.decision_ms||x.entry_ms>x.available_ms)))return false;
  if(x.state==='sampled_closed')return stamp(x.entry_ms)&&stamp(x.exit_ms)&&x.exit_ms>x.entry_ms&&x.exit_ms<=x.available_ms&&pos(x.exit_credit)&&finite(x.sampled_net_pnl);
  if(x.exit_ms!==null||x.exit_credit!==null||x.sampled_net_pnl!==null)return false;
  return x.state==='sampled_holding'?stamp(x.entry_ms):x.state==='incomplete'||x.entry_ms===null;
 }catch{return false;}
}
export function CurrentLifecycleCard({x,now}:{x:CurrentLifecycle;now:number}){
 const fmt=(v:number|null)=>v===null?'Unavailable':v.toLocaleString('en-IN',{maximumFractionDigits:2});
 const entry=x.entry_debit===null?null:x.entry_debit/x.quantity;
 const signed=entry===null?null:x.displayed_sell_vwap-entry;
 const levels=[{label:'SL',value:x.stop_reference},{label:'ENTRY',value:entry},{label:'T1',value:x.target_reference}]
   .filter((l):l is {label:string;value:number}=>l.value!==null);
 const min=Math.min(...levels.map(l=>l.value)),max=Math.max(...levels.map(l=>l.value));
 const posX=(v:number)=>12+296*(v-min)/(max-min||1);
 return <details className="pcr-radar-card pcr-lifecycle-card">
  <summary><div className="pcr-radar-top"><strong>{x.underlying} <small>{fmt(x.spot)}</small></strong>
   <time>{new Date(x.decision_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})}</time></div>
   <div className="pcr-radar-main"><div><strong>{x.strike} {x.side==='call'?'CE':x.side==='put'?'PE':'CE + PE'}</strong><small>{x.expiry}</small></div>
   <div><strong>{fmt(x.displayed_sell_vwap)}</strong><small>{signed===null?'Last observed sell VWAP':(signed>=0?'+':'')+fmt(signed)+' points from hypothetical entry'}</small></div></div>
   <small>{x.state.replaceAll('_',' ')} · {now-x.quote_ms>30000?'Last observed (stale)':'Sampled research'}</small></summary>
  <p>{x.reason}</p>
  {levels.length===3&&<div className="pcr-lifecycle-levels">
    <svg className="pcr-lifecycle-track" viewBox="0 0 320 24" role="img" aria-label="Hypothetical premium levels">
      <line x1="12" y1="12" x2="308" y2="12" stroke="currentColor" strokeOpacity=".3"/>
      {levels.map(l=>l.label==='ENTRY'?<rect key={l.label} x={posX(l.value)-4} y="4" width="8" height="16" fill="currentColor"/>:<circle key={l.label} cx={posX(l.value)} cy="12" r="4" fill="currentColor" fillOpacity=".65"/>)}
    </svg>{levels.map(l=><span key={l.label}><strong>{l.label}</strong> {fmt(l.value)}</span>)}
  </div>}
  <dl><div><dt>Spot at signal / last observation</dt><dd>{fmt(x.spot_at_signal)} / {fmt(x.spot)}</dd></div>
   <div><dt>Initial entry reference / frozen cap</dt><dd>{fmt(x.entry_reference)} / {fmt(x.max_entry)}</dd></div>
   <div><dt>Last observed buy / sell VWAP</dt><dd>{fmt(x.displayed_buy_vwap)} / {fmt(x.displayed_sell_vwap)}</dd></div>
   <div><dt>Hypothetical entry / trailing reference</dt><dd>{fmt(entry)} / {fmt(x.trail_reference)}</dd></div>
   <div><dt>Sampled net P&amp;L (₹)</dt><dd>{fmt(x.sampled_net_pnl)}</dd></div>
   <div><dt>Last mark / MFE / MAE (₹)</dt><dd>{fmt(x.last_mark_net_pnl)} / {fmt(x.mfe_rupees)} / {fmt(x.mae_rupees)}</dd></div>
   <div><dt>Actual P&amp;L</dt><dd>Unavailable</dd></div></dl>
  <p>No order or actual fill. Combined dual premium is not atomic execution; stop and target references are not guaranteed fills.</p>
 </details>;
}
