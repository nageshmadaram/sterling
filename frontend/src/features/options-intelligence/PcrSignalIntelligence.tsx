import type {ReactNode} from 'react';
import {classifyPriceOiRegime} from '../../components/kite/board/signalPrimer';
import type {EvidenceCard} from './pcrCardEvidence';

import {readIntelligence,formatChange,type Intelligence} from './pcrCardEvidence';
export {readIntelligence,type Intelligence} from './pcrCardEvidence';

const sides=['call','put'] as const;
type Direction='CE'|'PE'|'ND';
const fmt=(n:number)=>n.toLocaleString('en-IN',{maximumFractionDigits:2});
const price=(n:number)=>n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
function Change({value,suffix='',fixed=false}:{value:number|null; suffix?:string;fixed?:boolean}){
 const change=value===null?null:formatChange(value,fixed);
 return <span data-tone={change?.tone??'neutral'}>{change===null?'—':change.text+suffix}</span>;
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
function priceDirection(c:EvidenceCard,e:Intelligence):Direction{
 if(e.premium_change<=0)return 'ND';
 return c.side==='call'&&e.spot_change>0?'CE':c.side==='put'&&e.spot_change<0?'PE':'ND';
}
function growthText(ce:number,pe:number){
 if(ce>0&&pe>0&&ce!==pe)return (pe>ce?'Put':'Call')+' OI increased '+(Math.max(ce,pe)/Math.min(ce,pe)).toLocaleString('en-IN',{maximumFractionDigits:1})+' times as much as '+(pe>ce?'Call':'Put')+' OI.';
 if(ce===pe)return 'Both sides recorded equal net OI changes.';
 return 'Net OI '+(ce>=0&&pe>=0?'increased more on the '+(ce>pe?'call':'put')+' side.':'changes are shown above; they do not identify buying or writing.');
}
function PriceLevels({c,e}:{c:EvidenceCard;e:Intelligence}){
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
export type PartialObservation={spot:number;spot_change:number|null;premium_change:number|null;side:'call'|'put';premiumLabel:string};
export function PcrSignalIntelligence({card:c,partial}:{card:EvidenceCard|null;partial?:PartialObservation}){
 const e=c?readIntelligence(c):null;
 if(!c||!e)return <div className="pcr-intelligence">{sections.map(name=>{
 const direction:Direction=partial&&partial.premium_change!==null&&partial.premium_change>0&&partial.spot_change!==null?(partial.side==='call'&&partial.spot_change>0?'CE':partial.side==='put'&&partial.spot_change<0?'PE':'ND'):'ND';
 return <Section key={name} title={name} wave={name==='Option Volatility'} direction={name==='Market Intelligence'?direction:name==='Stock Movement'&&partial&&partial.spot_change!==null?(partial.spot_change>0?'CE':partial.spot_change<0?'PE':'ND'):'ND'}>
 {partial&&name==='Market Intelligence'?<><div className="pcr-intel-two"><Metric label="Stock Price"><Change value={partial.spot_change} fixed/></Metric><Metric label={partial.premiumLabel}><Change value={partial.premium_change} fixed/></Metric></div><Note>{partial.spot_change===null?'Previous decision observation unavailable.':'Previous aligned decision tick comparison; PCR context unavailable.'}</Note></>:partial&&name==='Stock Movement'?<div className="pcr-intel-value">{price(partial.spot)} <Change value={partial.spot_change} suffix=" pts" fixed/></div>:<Note>Observation data unavailable.</Note>}
 </Section>;})}</div>;
 const label=c.side==='dual'?'Pair':c.side==='call'?'Call':'Put',direction=priceDirection(c,e);
 const oiRegime=classifyPriceOiRegime(e.premium_change,e.oi_change);
 const ce=e.totals.call,pe=e.totals.put,total=ce+pe,oldPcr=e.prior_totals.call?e.prior_totals.put/e.prior_totals.call:null,pcr=ce?pe/ce:null;
 const ceNet=ce-e.prior_totals.call,peNet=pe-e.prior_totals.put,maxNet=Math.max(Math.abs(ceNet),Math.abs(peNet));
 const balance=ce&&pe!==ce?Math.abs(pe-ce)/ce*100:null;
 return <div className="pcr-intelligence">
 <Section title="Market Intelligence" direction={direction}>
 <div className="pcr-intel-two"><Metric label="Stock Price"><Change value={e.spot_change} fixed/></Metric><Metric label={label+' Premium'}><Change value={e.premium_change} fixed/></Metric></div>
 <Note>{direction==='CE'?'Stock and call prices are moving upward together.':direction==='PE'?'Stock price is falling while put premium is rising.':c.side==='dual'?'Combined CE + PE premium is non-directional evidence.':'Stock and selected premium do not confirm a common direction.'}</Note></Section>
 <Section title="Price & Open Interest" direction={direction!=='ND'&&e.oi_change>0?direction:'ND'}>
 <div className="pcr-intel-two"><Metric label={label+' Premium'}>{price(c.ltp)} <Change value={e.premium_change} fixed/></Metric><Metric label={label+' OI'}>{fmt(e.oi)} <Change value={e.oi_change}/></Metric></div>
 <Note>{oiRegime?<><strong data-tone={oiRegime.tone}>{oiRegime.label}</strong>{' · '+oiRegime.detail+'. '}</>:null}{label+' premium '+(e.premium_change>0?'rose':e.premium_change<0?'fell':'was unchanged')+' as '+(c.side==='dual'?'combined selected-strike OI ':'outstanding OI ')+(e.oi_change>0?'increased':e.oi_change<0?'decreased':'was unchanged')+'.'}</Note></Section>
 <Section title="Fresh Positions">
 {sides.map((side,i)=>{const net=side==='call'?ceNet:peNet;return <div className="pcr-intel-fresh" key={side}><div className="pcr-intel-fresh-row"><span>{side==='call'?'CE':'PE'}</span><div className="pcr-intel-bar" aria-hidden="true"><i data-tone={i===0?'up':'down'} style={{width:(maxNet?Math.abs(net)/maxNet*100:0)+'%'}}/></div><Change value={net}/></div><div className="pcr-intel-fresh-detail"><span>Added <Change value={e.additions[side]}/></span><span>Reduced <Change value={-e.reductions[side]}/></span></div></div>;})}
 <Note>{growthText(ceNet,peNet)}</Note></Section>
 <Section title="Positioning Balance"><div className="pcr-intel-value">PCR {pcr===null?'—':pcr.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})} <Change value={pcr!==null&&oldPcr!==null?pcr-oldPcr:null}/></div>
 {total>0&&<div className="pcr-intel-comparison"><span>CE {(ce/total*100).toFixed(1)}%</span><div className="pcr-intel-bar"><i data-tone="up" style={{width:ce/total*100+'%'}}/><i data-tone="down" style={{width:pe/total*100+'%'}}/></div><span>{(pe/total*100).toFixed(1)}% PE</span></div>}
 <Note>{!ce?'Call OI is zero; PCR is unavailable.':pe===ce?'Put and Call OI are equal.':'Put OI is '+fmt(balance!)+'% '+(pe>ce?'higher':'lower')+' than Call OI.'}</Note></Section>
 <Section title="Option Volatility" wave>
 <div className="pcr-intel-two">{([{label:'CE Volatility',v:e.call_iv,d:e.call_iv_change},{label:'PE Volatility',v:e.put_iv,d:e.put_iv_change}]).map(x=><Metric key={x.label} label={x.label}>{x.v===null?'—':fmt(x.v)+'%'} <Change value={x.d} suffix=" pp"/></Metric>)}</div>
 <Note>{e.call_iv_change===null||e.put_iv_change===null?'Reported ATM volatility change unavailable.':e.call_iv_change>0&&e.put_iv_change>0?'Volatility is rising on both sides. Direction unclear.':e.call_iv_change<0&&e.put_iv_change<0?'Volatility is falling for both options, which can reduce premiums.':'ATM volatility changes do not establish a CE or PE direction.'}</Note></Section>
 <Section title="Key Price Levels"><PriceLevels c={c} e={e}/></Section>
 <Section title="Stock Movement" direction={e.spot_change>0?'CE':e.spot_change<0?'PE':'ND'}><div className="pcr-intel-value">{price(c.spot)} <Change value={e.spot_change} suffix=" pts" fixed/></div></Section>
 <p className="pcr-intel-foot">Captured at signal · {fmt((e.source_ms-e.prior_ms)/1000)}s change · {e.strike_count} returned strikes · OI in provider units · Reported IV at ATM {fmt(e.atm_strike)}. Direction is descriptive, not entry approval.</p>
 </div>;
}
