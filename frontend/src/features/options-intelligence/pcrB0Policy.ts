export const b0Fields={
 price_oi:['premium_change_pct','relative_oi_change','delta_oi'],
 fresh_positioning:['addition_imbalance','reduction_imbalance'],
 relative_positioning:['oi_pcr','prior_oi_pcr','atm_oi_pcr'],
 pcr_iv_dynamics:['pcr_velocity_per_minute','pcr_acceleration_per_minute2','reported_atm_skew_pp','reported_atm_call_change_pp','reported_atm_put_change_pp'],
 concentrations_max_pain:['opposing_prior_share','opposing_current_share','listed_min','listed_max'],
 price_action:['prior_return_bps','current_return_bps'],
} as const;
export const b0Features=Object.keys(b0Fields) as (keyof typeof b0Fields)[];
export type B0Rule={field:string;op:'gte'|'lte';value:number};
export type B0Policy={version:'pcr-six-principle-b0-v1';missing_policy:'reject_shared_window';call:Record<string,B0Rule[]>;put:Record<string,B0Rule[]>};
export function validB0Policy(p:unknown):p is B0Policy{
 if(!p||typeof p!=='object')return false;
 const x=p as B0Policy;
 return x.version==='pcr-six-principle-b0-v1'&&x.missing_policy==='reject_shared_window'&&['call','put'].every(side=>{
  const groups=x[side as 'call'|'put'];
  return groups&&Object.keys(groups).length===6&&b0Features.every(g=>Array.isArray(groups[g])&&groups[g].length>=1&&groups[g].length<=8&&groups[g].every(r=>
   (b0Fields[g] as readonly string[]).includes(r.field)&&['gte','lte'].includes(r.op)&&typeof r.value==='number'&&Number.isFinite(r.value)&&Math.abs(r.value)<=1e12));
 });
}
export function parseB0Policy(v:Record<string,string>):B0Policy|null{
 const groups=(side:string)=>Object.fromEntries(b0Features.map(g=>[g,[{field:v[side+'_'+g+'_field'],op:v[side+'_'+g+'_op'],
  value:v[side+'_'+g+'_value']?.trim()?Number(v[side+'_'+g+'_value']):NaN}]]));
 const p={version:'pcr-six-principle-b0-v1',missing_policy:'reject_shared_window',call:groups('call'),put:groups('put')};
 return validB0Policy(p)?p:null;
}
