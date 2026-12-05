import type {ReplayScope} from './PcrReplay';

type Pair={call:number;put:number};
type Leg={symbol:string;oi:number;delta_oi:number;relative_oi_change:number|null;premium_change_pct:number|null;quadrant:string};
type Strike={strike:number;call:Leg;put:Leg};
type Concentration={strikes:number[];share:number|null};
export type EvidenceReply={account_id:string;underlying:string;exchange:string;expiry:string;snapshot_ids:string[];calendar_policy:string;
  result:{version:string;qualified:false;scope:{provider:string;underlying:string;exchange:string;expiry:string};source_evidence_ms:number;strike_count:number;interval_minutes:number;
    price_oi:{rows:Strike[];futures_quadrants:null};
    fresh_oi:{additions:Pair;reductions:Pair;addition_imbalance:number|null;reduction_imbalance:number|null;addition_pcr:number|null;reduction_pcr:number|null;addition_sign_persistent:boolean|null;reduction_sign_persistent:boolean|null;convention:string};
    oi_dynamics:{totals:Pair;prior_totals:Pair;absolute_change:Pair;relative_change:{call:number|null;put:number|null};pcr_velocity_per_minute:number|null;pcr_acceleration_per_minute2:number|null;concentration:Record<'call'|'put',{prior:Concentration;current:Concentration}>};
    pcr_iv:{oi_pcr:number|null;prior_oi_pcr:number|null;cumulative_volume_pcr:number|null;interval_volume_pcr:number|null;atm_strike:number;atm_oi_pcr:number|null;reported_atm_call_iv_pct:number|null;reported_atm_put_iv_pct:number|null;reported_atm_skew_pp:number|null;reported_atm_call_change_pp:number|null;reported_atm_put_change_pp:number|null;iv_term_structure:null;premium_attribution:null};
    max_pain:{minimizing_listed_strikes:number[];listed_min:number;listed_max:number;objective:number;unit:string;settlement_prediction:false;coverage:string}|null;
    price_action:{spot_returns_bps:(number|null)[];spot:number;futures:null;breadth:null;opening_range:null;regime:null};limitations:string[]}};
const f=(v:unknown)=>typeof v==='number'&&Number.isFinite(v);
const n=(v:unknown)=>v===null||f(v);
const fmt=(v:unknown)=>f(v)?(v as number).toLocaleString('en-IN',{maximumFractionDigits:4}):'Unavailable';
const yn=(v:boolean|null)=>v===null?'Unavailable':v?'Yes':'No';
const pair=(v:Pair|undefined)=>Boolean(v&&f(v.call)&&f(v.put));
const leg=(v:Leg|undefined)=>Boolean(v&&typeof v.symbol==='string'&&f(v.oi)&&f(v.delta_oi)&&n(v.relative_oi_change)&&n(v.premium_change_pct)&&['premium_up_oi_up','premium_up_oi_down','premium_down_oi_up','premium_down_oi_down','no_joint_change'].includes(v.quadrant));
const concentration=(v:Concentration|undefined)=>Boolean(v&&Array.isArray(v.strikes)&&v.strikes.every(f)&&n(v.share));
export function validEvidence(x:EvidenceReply,scope:ReplayScope,ids:string[],expiry:string){
  const r=x?.result,oi=r?.oi_dynamics,flow=r?.fresh_oi,iv=r?.pcr_iv,pa=r?.price_action;
  return Boolean(x&&x.account_id===scope.account&&x.underlying===scope.underlying&&x.exchange===scope.venue&&x.expiry===expiry&&
    Array.isArray(x.snapshot_ids)&&x.snapshot_ids.length===3&&ids.length===3&&x.snapshot_ids.every((id,i)=>id===ids[i])&&
    typeof x.calendar_policy==='string'&&r&&r.version==='pcr-six-principles-v1'&&r.qualified===false&&r.scope?.provider==='kite'&&
    r.scope.underlying===scope.underlying&&r.scope.exchange===scope.venue&&r.scope.expiry===expiry&&
    Number.isSafeInteger(r.source_evidence_ms)&&r.source_evidence_ms>0&&r.source_evidence_ms<4102444800000&&f(r.interval_minutes)&&r.interval_minutes>0&&
    Number.isInteger(r.strike_count)&&r.strike_count>0&&r.strike_count<=1000&&Array.isArray(r.price_oi?.rows)&&r.price_oi.rows.length===r.strike_count&&
    r.price_oi.rows.every(w=>w&&f(w.strike)&&leg(w.call)&&leg(w.put))&&r.price_oi.futures_quadrants===null&&
    flow&&pair(flow.additions)&&pair(flow.reductions)&&[flow.addition_imbalance,flow.reduction_imbalance,flow.addition_pcr,flow.reduction_pcr].every(n)&&
    [true,false,null].includes(flow.addition_sign_persistent)&&[true,false,null].includes(flow.reduction_sign_persistent)&&
    oi&&pair(oi.totals)&&pair(oi.prior_totals)&&pair(oi.absolute_change)&&oi.relative_change&&n(oi.relative_change.call)&&n(oi.relative_change.put)&&
    n(oi.pcr_velocity_per_minute)&&n(oi.pcr_acceleration_per_minute2)&&(['call','put'] as const).every(s=>concentration(oi.concentration?.[s]?.prior)&&concentration(oi.concentration?.[s]?.current))&&
    iv&&f(iv.atm_strike)&&[iv.oi_pcr,iv.prior_oi_pcr,iv.cumulative_volume_pcr,iv.interval_volume_pcr,iv.atm_oi_pcr,iv.reported_atm_call_iv_pct,iv.reported_atm_put_iv_pct,iv.reported_atm_skew_pp,iv.reported_atm_call_change_pp,iv.reported_atm_put_change_pp].every(n)&&iv.iv_term_structure===null&&iv.premium_attribution===null&&
    (r.max_pain===null||(r.max_pain&&r.max_pain.settlement_prediction===false&&r.max_pain.coverage==='returned_strikes_only'&&Array.isArray(r.max_pain.minimizing_listed_strikes)&&r.max_pain.minimizing_listed_strikes.length>0&&r.max_pain.minimizing_listed_strikes.every(f)&&f(r.max_pain.objective)))&&
    pa&&f(pa.spot)&&Array.isArray(pa.spot_returns_bps)&&pa.spot_returns_bps.length===2&&pa.spot_returns_bps.every(n)&&pa.futures===null&&pa.breadth===null&&pa.opening_range===null&&pa.regime===null&&
    Array.isArray(r.limitations)&&r.limitations.every(s=>typeof s==='string'));
}
function Metrics({items}:{items:[string,unknown][]}){
  return <dl>{items.map(([name,value])=><div key={name}><dt>{name}</dt><dd>{typeof value==='string'?value:fmt(value)}</dd></div>)}</dl>;
}
export function PcrSixPrinciples({reply}:{reply:EvidenceReply}){
  const r=reply.result,flow=r.fresh_oi,oi=r.oi_dynamics,iv=r.pcr_iv;
  return <section className="pcr-radar-card" aria-label="Six-principle PCR evidence">
    <h4>Six-principle evidence — descriptive only</h4>
    <p>{r.strike_count} identical strikes · latest interval {fmt(r.interval_minutes)} min · {new Date(r.source_evidence_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST · 0 qualified signals</p>
    <details open><summary>1. Price and open interest</summary><div className="pcr-coverage-scroll"><table><caption>Latest interval, premium/OI quadrants</caption><thead><tr><th>Strike</th><th>CE ΔOI</th><th>CE behavior</th><th>PE ΔOI</th><th>PE behavior</th></tr></thead><tbody>{r.price_oi.rows.map(w=><tr key={w.strike}><th scope="row">{fmt(w.strike)}</th><td>{fmt(w.call.delta_oi)}</td><td>{w.call.quadrant.replaceAll('_',' ')}</td><td>{fmt(w.put.delta_oi)}</td><td>{w.put.quadrant.replaceAll('_',' ')}</td></tr>)}</tbody></table></div><p>Futures quadrants unavailable. No identification of writers or covering.</p></details>
    <details open><summary>2. Fresh additions and reductions</summary><Metrics items={[
      ['CE additions',flow.additions.call],['PE additions',flow.additions.put],['CE reductions',flow.reductions.call],['PE reductions',flow.reductions.put],['Addition imbalance (PE − CE)',flow.addition_imbalance],['Reduction imbalance (CE − PE)',flow.reduction_imbalance],['Addition PCR',flow.addition_pcr],['Reduction PCR',flow.reduction_pcr],['Addition sign persisted',yn(flow.addition_sign_persistent)],['Reduction sign persisted',yn(flow.reduction_sign_persistent)]
    ]}/></details>
    <details><summary>3. OI dynamics</summary><Metrics items={[
      ['CE total',oi.totals.call],['PE total',oi.totals.put],['CE net change',oi.absolute_change.call],['PE net change',oi.absolute_change.put],['CE relative change (%)',oi.relative_change.call===null?null:oi.relative_change.call*100],['PE relative change (%)',oi.relative_change.put===null?null:oi.relative_change.put*100],['PCR velocity / minute',oi.pcr_velocity_per_minute],['PCR acceleration / minute²',oi.pcr_acceleration_per_minute2]
    ]}/>{(['call','put'] as const).map(s=><p key={s}>{s.toUpperCase()} concentration: {oi.concentration[s].prior.strikes.join(', ')||'Unavailable'} → {oi.concentration[s].current.strikes.join(', ')||'Unavailable'} · share {fmt(oi.concentration[s].current.share)}. Not position transfers.</p>)}</details>
    <details><summary>4. PCR and reported IV</summary><Metrics items={[
      ['Visible OI PCR',iv.oi_pcr],['Prior OI PCR',iv.prior_oi_pcr],['Cumulative volume PCR',iv.cumulative_volume_pcr],['Interval volume PCR',iv.interval_volume_pcr],['ATM strike',iv.atm_strike],['ATM PCR',iv.atm_oi_pcr],['Reported CE IV (%)',iv.reported_atm_call_iv_pct],['Reported PE IV (%)',iv.reported_atm_put_iv_pct],['Reported PE − CE IV (pp)',iv.reported_atm_skew_pp],['CE IV change (pp)',iv.reported_atm_call_change_pp],['PE IV change (pp)',iv.reported_atm_put_change_pp]
    ]}/><p>IV term structure and premium attribution unavailable; reported IV is not verified live IV.</p></details>
    <details><summary>5. Visible-chain max pain reference</summary><p>{r.max_pain?'Minimizing listed strikes: '+r.max_pain.minimizing_listed_strikes.map(fmt).join(', '):'Unavailable'}. Raw OI-weighted strike-distance objective, not verified monetary payout or settlement forecast.</p></details>
    <details><summary>6. Observed price action</summary><Metrics items={[[ 'Spot',r.price_action.spot],['Prior interval spot return (bps)',r.price_action.spot_returns_bps[0]],['Latest interval spot return (bps)',r.price_action.spot_returns_bps[1]]]}/><p>Aligned futures, breadth, opening range and regime unavailable.</p></details>
    {r.limitations.map((v,i)=><p key={i}>{v}</p>)}
  </section>;
}
