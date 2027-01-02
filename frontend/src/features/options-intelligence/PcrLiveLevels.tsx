import {createContext,useContext,useEffect,useState,type ReactNode} from 'react';
import {useKiteQuote} from '../../hooks/useKite';
import type {DynamicLevels} from './PcrLevels';

const Quotes=createContext<Record<string,{last_price?:number;timestamp?:string}>>({});
export function PcrLiveLevels({symbols,children}:{symbols:string[];children:ReactNode}){
 if(!symbols.length)return <>{children}</>;
 return <Subscribed symbols={symbols}>{children}</Subscribed>;
}
function Subscribed({symbols,children}:{symbols:string[];children:ReactNode}){
 const quote=useKiteQuote([...new Set(symbols)].slice(0,100),true,10000);
 return <Quotes.Provider value={quote.isError?{}:quote.data??{}}>{children}</Quotes.Provider>;
}
export function observedPremium(quotes:Record<string,{last_price?:number;timestamp?:string}>,keys:string[],start:number,now:number){
 if(Math.floor((start+19800000)/86400000)!==Math.floor((now+19800000)/86400000))return;
 let sum=0;
 const stamps=[];
 for(const key of keys){
  const q=quotes[key];
  if(!q?.timestamp||!q.last_price||!Number.isFinite(q.last_price)||q.last_price<=0)return;
  const raw=q.timestamp.replace(' ','T');
  const t=Date.parse(/(Z|[+-]\d\d:?\d\d)$/.test(raw)?raw:raw+'+05:30');
  if(!Number.isFinite(t)||t<=start||t>now||now-t>30000)return;
  stamps.push(t);
  sum+=q.last_price;
 }
 if(stamps.length&&Math.max(...stamps)-Math.min(...stamps)<=1000)return sum;
}
export function useObservedLevels(exchange:string,symbol:string,time:number,levels?:DynamicLevels|null){
 const quotes=useContext(Quotes);
 const keys=symbol.split(' + ').map(s=>exchange+':'+s);
 const price=observedPremium(quotes,keys,time,Date.now());
 const [first,setFirst]=useState<'sl'|'target'>();
 const hit=price&&levels?(price<=levels.stop_reference?'sl':price>=levels.target_reference?'target':undefined):undefined;
 useEffect(()=>{if(hit)setFirst(old=>old??hit);},[hit]);
 return {price,hit:first??hit};
}
