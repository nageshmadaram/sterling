import type {ReactNode} from 'react';
import type {Card} from './PcrAutomaticScan';

type Sides={call:number;put:number};
export type Intelligence={
 version:'pcr-card-intelligence-v1';qualified:false;source_ms:number;prior_ms:number;strike_count:number;
 premium_change:number;oi:number;oi_change:number;spot_change:number;
 additions:Sides;reductions:Sides;totals:Sides;prior_totals:Sides;atm_strike:number;
 call_iv:number|null;put_iv:number|null;call_iv_change:number|null;put_iv_change:number|null;
 call_walls:number[];put_walls:number[];max_pain:number[];
};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const units=(x:unknown):x is number=>finite(x)&&Number.isSafeInteger(x)&&x>=0;
const positive=(x:unknown):x is number=>finite(x)&&x>0;
const sides=['call','put'] as const;
export function readIntelligence(c:Card):Intelligence|null{
 try{
  const e=c.intelligence as Intelligence|undefined|null;
  if(!e||e.version!=='pcr-card-intelligence-v1'||e.qualified!==false||c.side==='dual'||
   !units(e.source_ms)||!units(e.prior_ms)||e.source_ms<c.quote_ms||e.source_ms>c.signal_ms||
   e.source_ms<=e.prior_ms||e.source_ms-e.prior_ms>180000||!units(e.strike_count)||e.strike_count<1||e.strike_count>1000||
   ![e.premium_change,e.spot_change].every(finite)||c.ltp-e.premium_change<=0||c.spot-e.spot_change<=0||
   !units(e.oi)||!Number.isSafeInteger(e.oi_change)||!units(e.oi-e.oi_change)||!positive(e.atm_strike))return null;
  for(const side of sides){
   if(![e.additions[side],e.reductions[side],e.totals[side],e.prior_totals[side]].every(units)||
    e.additions[side]-e.reductions[side]!==e.totals[side]-e.prior_totals[side])return null;
  }
  if(!units(e.totals.call+e.totals.put)||!units(e.prior_totals.call+e.prior_totals.put)||
    e.oi>e.totals[c.side]||e.oi-e.oi_change>e.prior_totals[c.side])return null;
  for(const [v,d] of [[e.call_iv,e.call_iv_change],[e.put_iv,e.put_iv_change]]){
   if(v!==null&&(!positive(v)||v>500))return null;
   if(d!==null&&(!finite(d)||v===null||v-d<=0||v-d>500))return null;
  }
  if(![e.call_walls,e.put_walls,e.max_pain].every(a=>Array.isArray(a)&&a.length<=e.strike_count&&a.every(positive)&&new Set(a).size===a.length))return null;
  return e;
 }catch{return null;}
}
type Direction='CE'|'PE'|'ND';
const fmt=(n:number)=>n.toLocaleString('en-IN',{maximumFractionDigits:2});
const price=(n:number)=>n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
const signed=(n:number,decimals=2)=>{const rounded=Number(n.toFixed(decimals));return (rounded>0?'+':rounded<0?'−':'')+fmt(Math.abs(rounded));};
const tone=(n:number)=>n>0?'up':n<0?'down':'neutral';
function Change({value,suffix='',fixed=false}:{value:number|null; suffix?:string;fixed?:boolean}){
 return <span data-tone={value===null?'neutral':tone(value)}>{value===null?'—':(fixed?((value>0?'+':value<0?'−':'')+price(Math.abs(value))):signed(value))+suffix}</span>;
}
function Status({direction,wave=false}:{direction:Direction;wave?:boolean}){
 return <span className="pcr-intel-direction" data-tone={direction==='CE'?'up':direction==='PE'?'down':'neutral'} title={direction==='ND'?'No confirmed direction':direction+' directional evidence, not a trade authorization'}><svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={direction==='CE'?'m2 14 6-6 4 4 6-8m-6 0h6v6':direction==='PE'?'m2 5 6 6 4-4 6 8m-6 0h6V9':wave?'M1 10c3-11 6-11 9 0s6 11 9 0':'M3 6h14m-4-4 4 4-4 4M17 14H3m4-4-4 4 4 4'}/></svg>{direction}</span>;
}
function Section({title,direction='ND',wave=false,children}:{title:string;direction?:Direction;wave?:boolean;children:ReactNode}){
 return <section className="pcr-intel-section" aria-label={title}><div className="pcr-intel-head"><h3>{title}</h3><Status direction={direction} wave={wave}/></div>{children}</section>;
}
function Metric({label,children}:{label:string;children:ReactNode}){
 return <div className="pcr-intel-cell"><span>{label}</span><div className="pcr-intel-value">{children}</div></div>;
}
function Note({children}:{children:ReactNode}){return <p className="pcr-intel-note">{children}</p>;}
const sections=['Market Intelligence','Price & Open Interest','Fresh Positions','Positioning Balance','Option Volatility','Key Price Levels','Stock Movement'];
function priceDirection(c:Card,e:Intelligence):Direction{
 if(e.premium_change<=0)return 'ND';
 return c.side==='call'&&e.spot_change>0?'CE':c.side==='put'&&e.spot_change<0?'PE':'ND';
}
function growthText(ce:number,pe:number){
 if(ce>0&&pe>0&&ce!==pe)return (pe>ce?'Put':'Call')+' OI increased '+(Math.max(ce,pe)/Math.min(ce,pe)).toLocaleString('en-IN',{maximumFractionDigits:1})+' times as much as '+(pe>ce?'Call':'Put')+' OI.';
 if(ce===pe)return 'Both sides recorded equal net OI changes.';
 return 'Net OI '+(ce>=0&&pe>=0?'increased more on the '+(ce>pe?'call':'put')+' side.':'changes are shown above; they do not identify buying or writing.');
}
function PriceLevels({c,e}:{c:Card;e:Intelligence}){
 // Tied strikes are shown in full. Never choose an arbitrary wall or max-pain strike.
 const entries=[{name:'PE OI Wall',values:e.put_walls},{name:'Max Pain',values:e.max_pain},{name:'CE OI Wall',values:e.call_walls}];
 const all=[c.spot,...entries.flatMap(x=>x.values)],lo=Math.min(...all),hi=Math.max(...all);
 const range=hi-lo,at=(n:number)=>range?100*(n-lo)/range:50;
 const nearest=[...new Set(entries.flatMap(x=>x.values))].sort((a,b)=>Math.abs(a-c.spot)-Math.abs(b-c.spot)||a-b);
 const distance=nearest.length?Math.abs(nearest[0]-c.spot):null;
 const ties=distance===null?[]:nearest.filter(v=>Math.abs(Math.abs(v-c.spot)-distance)<1e-9);
 return <><div className="pcr-intel-three">{entries.map(x=><div key={x.name}><span>{x.name}</span><div>{x.values.length?x.values.map(fmt).join(', '):'—'}</div></div>)}</div>
 {nearest.length>0&&<div className="pcr-intel-track" role="img" aria-label={'Stock price '+fmt(c.spot)+' on the returned strike reference scale'}>{entries.flatMap((x,i)=>x.values.map(v=><span key={i+':'+v} className="pcr-intel-tick" data-tone={i===0?'down':i===2?'up':'neutral'} style={{left:at(v)+'%'}}/>))}<span className="pcr-intel-marker" style={{left:at(c.spot)+'%'}} title={'Stock price '+fmt(c.spot)}/></div>}
 <Note>{ties.length?ties.length===1?'Nearest reference: '+fmt(ties[0])+' · '+fmt(distance!)+' pts '+(ties[0]>c.spot?'above':ties[0]<c.spot?'below':'away')+'.':'Equally near references: '+ties.map(fmt).join(', ')+' · '+fmt(distance!)+' pts away.':'Price-level references unavailable.'}</Note></>;
}
export function PcrSignalIntelligence({card:c}:{card:Card}){
 const e=readIntelligence(c);
 if(!e)return <div className="pcr-intelligence">{sections.map(name=><Section key={name} title={name} wave={name==='Option Volatility'}><Note>Observation data unavailable.</Note></Section>)}</div>;
 const label=c.side==='call'?'Call':'Put',direction=priceDirection(c,e);
 const ce=e.totals.call,pe=e.totals.put,total=ce+pe,oldPcr=e.prior_totals.call?e.prior_totals.put/e.prior_totals.call:null,pcr=ce?pe/ce:null;
 const ceNet=ce-e.prior_totals.call,peNet=pe-e.prior_totals.put,maxNet=Math.max(Math.abs(ceNet),Math.abs(peNet));
 const balance=ce&&pe!==ce?Math.abs(pe-ce)/ce*100:null;
 return <div className="pcr-intelligence">
 <Section title="Market Intelligence" direction={direction}>
 <div className="pcr-intel-two"><Metric label="Stock Price"><Change value={e.spot_change} fixed/></Metric><Metric label={label+' Premium'}><Change value={e.premium_change} fixed/></Metric></div>
 <Note>{direction==='CE'?'Stock and call prices are moving upward together.':direction==='PE'?'Stock price is falling while put premium is rising.':'Stock and selected premium do not confirm a common direction.'}</Note></Section>
 <Section title="Price & Open Interest" direction={direction!=='ND'&&e.oi_change>0?direction:'ND'}>
 <div className="pcr-intel-two"><Metric label={label+' Premium'}>{price(c.ltp)} <Change value={e.premium_change} fixed/></Metric><Metric label={label+' OI'}>{fmt(e.oi)} <Change value={e.oi_change}/></Metric></div>
 <Note>{label+' premium '+(e.premium_change>0?'rose':e.premium_change<0?'fell':'was unchanged')+' as outstanding OI '+(e.oi_change>0?'increased':e.oi_change<0?'decreased':'was unchanged')+'.'}</Note></Section>
 <Section title="Fresh Positions">
 {sides.map((side,i)=>{const net=side==='call'?ceNet:peNet;return <div className="pcr-intel-fresh" key={side}><div className="pcr-intel-fresh-row"><span>{side==='call'?'CE':'PE'}</span><div className="pcr-intel-bar" aria-hidden="true"><i data-tone={i===0?'up':'down'} style={{width:(maxNet?Math.abs(net)/maxNet*100:0)+'%'}}/></div><Change value={net}/></div><div className="pcr-intel-fresh-detail"><span>Added {fmt(e.additions[side])}</span><span>Reduced {fmt(e.reductions[side])}</span></div></div>;})}
 <Note>{growthText(ceNet,peNet)}</Note></Section>
 <Section title="Positioning Balance"><div className="pcr-intel-value">PCR {pcr===null?'—':fmt(pcr)} <Change value={pcr!==null&&oldPcr!==null?pcr-oldPcr:null}/></div>
 {total>0&&<div className="pcr-intel-comparison"><span>CE {(ce/total*100).toFixed(1)}%</span><div className="pcr-intel-bar"><i data-tone="up" style={{width:ce/total*100+'%'}}/><i data-tone="down" style={{width:pe/total*100+'%'}}/></div><span>{(pe/total*100).toFixed(1)}% PE</span></div>}
 <Note>{!ce?'Call OI is zero; PCR is unavailable.':pe===ce?'Put and Call OI are equal.':'Put OI is '+fmt(balance!)+'% '+(pe>ce?'higher':'lower')+' than Call OI.'}</Note></Section>
 <Section title="Option Volatility" wave>
 <div className="pcr-intel-two">{([{label:'CE Volatility',v:e.call_iv,d:e.call_iv_change},{label:'PE Volatility',v:e.put_iv,d:e.put_iv_change}]).map(x=><Metric key={x.label} label={x.label}>{x.v===null?'—':fmt(x.v)+'%'} <Change value={x.d} suffix=" pp"/></Metric>)}</div>
 <Note>{e.call_iv_change===null||e.put_iv_change===null?'Reported ATM volatility change unavailable.':e.call_iv_change>0&&e.put_iv_change>0?'Volatility is rising for both options. A drop could reduce both premiums.':e.call_iv_change<0&&e.put_iv_change<0?'Volatility is falling for both options, which can reduce premiums.':'ATM volatility changes do not establish a CE or PE direction.'}</Note></Section>
 <Section title="Key Price Levels"><PriceLevels c={c} e={e}/></Section>
 <Section title="Stock Movement" direction={e.spot_change>0?'CE':e.spot_change<0?'PE':'ND'}><div className="pcr-intel-value">{price(c.spot)} <Change value={e.spot_change} suffix=" pts" fixed/></div></Section>
 <p className="pcr-intel-foot">Captured at signal · {fmt((e.source_ms-e.prior_ms)/1000)}s change · {e.strike_count} returned strikes · OI in provider units · Reported IV at ATM {fmt(e.atm_strike)}. Direction is descriptive, not entry approval.</p>
 </div>;
}
