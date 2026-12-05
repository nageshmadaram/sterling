/** Conditional sell-VWAP levels; never actual orders or fills. */
export type PlanningLevels={
 version:'pcr-planning-levels-v1';target_reference:number;stop_reference:number|null;
 stop_reason:'not_configured'|'overnight_gap_risk'|'not_a_positive_below_entry_level'|null;
 round_trip_cost:number;target_rupees:number;stop_rupees:number|null;reference_only:true;actual_fill:false;
};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const positive=(x:unknown):x is number=>finite(x)&&x>0;
export function validPlanning(p:PlanningLevels|undefined,entry:number,qty:number,mode:string){
 if(p===undefined)return true; // Older response fixtures/servers may not supply levels.
 if(!p||p.version!=='pcr-planning-levels-v1'||p.reference_only!==true||p.actual_fill!==false||
  !positive(p.target_reference)||p.target_reference<=entry||!positive(p.target_rupees)||
  !finite(p.round_trip_cost)||p.round_trip_cost<0||
  !Number.isSafeInteger(qty)||qty<=0)return false;
 const close=(a:number,b:number)=>Math.abs(a-b)<=1e-7*Math.max(1,Math.abs(b));
 if(!close(p.target_reference,entry+(p.target_rupees+p.round_trip_cost)/qty))return false;
 if(mode==='btst')return p.stop_reference===null&&p.stop_reason==='overnight_gap_risk'&&p.stop_rupees===null;
 if(p.stop_reference===null)return (p.stop_reason==='not_configured'&&p.stop_rupees===null)||
  (p.stop_reason==='not_a_positive_below_entry_level'&&positive(p.stop_rupees)&&
   (entry+(p.round_trip_cost-p.stop_rupees)/qty<=0||p.stop_rupees<=p.round_trip_cost));
 return p.stop_reason===null&&positive(p.stop_reference)&&p.stop_reference<entry&&positive(p.stop_rupees)&&
  close(p.stop_reference,entry+(p.round_trip_cost-p.stop_rupees)/qty);
}
export function PlanningReferences({planning,dual=false}:{planning:PlanningLevels;dual?:boolean}){
 const fmt=(x:number)=>x.toLocaleString('en-IN',{maximumFractionDigits:4});
 return <dl aria-label="Conditional net outcome references">
   <div><dt>{dual?'Combined net target VWAP':'Net target VWAP'}</dt><dd>{fmt(planning.target_reference)} (₹{fmt(planning.target_rupees)} net objective)</dd></div>
   <div><dt>{dual?'Combined net stop VWAP':'Net stop VWAP'}</dt><dd>{planning.stop_reference!==null?fmt(planning.stop_reference):
    planning.stop_reason==='overnight_gap_risk'?'Unavailable — overnight gap risk':
    planning.stop_reason==='not_configured'?'Not configured':'No positive below-entry reference'}</dd></div>
   <div><dt>Assumed round-trip costs (₹)</dt><dd>{fmt(planning.round_trip_cost)}</dd></div>
   <div><dt>Execution status</dt><dd>Conditional reference only; not an order or fill</dd></div>
 </dl>;
}
