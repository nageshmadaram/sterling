import type {PcrSourceSnapshot,PcrInputLeg} from './pcrDataContract';
import {analyzeVisibleChain} from './model';
import {observePcr,volumePcr,comparePcr,closestStrike,type PcrObservation} from './pcrResearchModel';
import {readBook,quotePair} from './pcrQuoteEconomics';
import type {summarizeHistory} from './pcrPositioningHistory';

type Origin='API'|'Instrument master'|'Calculated'|'Inferred'|'Unavailable';
type State='Received'|'Partial'|'Missing'|'Not checked'|'Calculated'|'Not implemented'|'Not exposed'|'Unavailable';
export type CoverageRow={field:string;origin:Origin;status:State;detail:string};
const positive=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)&&x>0;
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const count=(x:unknown)=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=0;
function validOhlc(x:unknown){
  if(!x||typeof x!=='object')return false;
  const r=x as Record<string,unknown>;
  return positive(r.open)&&positive(r.high)&&positive(r.low)&&positive(r.close)&&r.low<=r.open&&r.open<=r.high;
}
export function pcrCoverage(s:PcrSourceSnapshot|undefined,baseline:PcrObservation|null=null,now=Date.now(),timeline:ReturnType<typeof summarizeHistory>=null):CoverageRow[]{
  const rows=Array.isArray(s?.rows)?s.rows:[];
  const legs=rows.flatMap(row=>[row?.call,row?.put]);
  const field=(name:string,origin:Origin,valid:(x:PcrInputLeg)=>boolean,detail:string):CoverageRow=>{
    const received=legs.filter(x=>x&&valid(x)).length;
    return {field:name,origin,status:!s?'Not checked':!received?'Missing':received===legs.length?'Received':'Partial',
      detail:(s?received+'/'+legs.length+' returned strike legs. ':'')+detail};
  };
  const staticRow=(name:string,origin:Origin,status:State,detail:string):CoverageRow=>({field:name,origin,status,detail});
  const observation=observePcr(s);
  const metrics=observation?analyzeVisibleChain(observation.rows.map(row=>({strike:row.strike,
    call:{oi:row.call.oi},put:{oi:row.put.oi}}))):null;
  const volume=volumePcr(observation);
  const comparison=baseline&&observation?comparePcr(baseline,observation):null;
  const nearest=observation?closestStrike(observation):null;
  const pair=nearest?quotePair(s,nearest.strike,now):null;
  const spotTimeValid=positive(s?.spotTime)&&Number.isSafeInteger(s.spotTime)&&s.spotTime<=now&&now-s.spotTime<=180_000;
  return [
    staticRow('Underlying price','API',!s?'Not checked':positive(s.spot)?'Received':'Missing',(positive(s?.spot)?s.spot.toLocaleString('en-IN',{maximumFractionDigits:2})+' · ':'')+(spotTimeValid?'Fresh full quote source time supplied.':'Spot source timestamp missing, stale or future-dated; no current aligned price analysis.')),
    staticRow('Underlying quote timestamp','API',!s?'Not checked':spotTimeValid?'Received':'Missing','Required for aligned underlying and option analysis; ≤180s research age, no future time.'),
    staticRow('Underlying quote OHLC','API',!s?'Not checked':validOhlc(s.spotOhlc)?'Received':'Missing','Session open/high/low and previous close; not a historical candle series.'),
    field('Option LTP','API',x=>positive(x.ltp),'Last trade price; not a fill price.'),
    field('Open interest (OI)','API',x=>count(x.oi),'Reported outstanding quantity, not signed seller positions.'),
    field('Session volume','API',x=>count(x.volume),'Cumulative volume; zero is valid.'),
    field('Option quote timestamp','API',x=>positive(x.quote_timestamp_ms)&&Number.isSafeInteger(x.quote_timestamp_ms)&&(!s||x.quote_timestamp_ms>=s.sourceTime),'Quote time, not an independent OI-update time.'),
    field('Best bid / ask','API',x=>positive(x.bid)&&positive(x.ask)&&x.bid<=x.ask,'Observed two-sided quote; depth size and fill are not certified.'),
    field('Market depth (up to five levels)','API',x=>readBook(x)!==null,'Validated two-sided nonzero price/quantity/order levels; displayed liquidity is not guaranteed execution.'),
    field('Option quote OHLC','API',x=>validOhlc(x.ohlc),'Session open/high/low and previous close; not a historical candle series.'),
    staticRow('Historical OHLCV','API','Not checked','Historical endpoint coverage must be audited separately.'),
    staticRow('Strike / expiry','Instrument master',!s?'Not checked':rows.length&&rows.every(x=>x&&positive(x.strike))?'Received':'Missing','Selected returned contracts only; no full-market coverage claim.'),
    field('Lot size / tick size','Instrument master',x=>positive(x.lot_size)&&count(x.lot_size)&&positive(x.tick_size),'Both master fields required for quantity and rounding.'),
    field('Implied volatility (IV)',s?.ivOrigin==='provider'?'API':'Calculated',x=>positive(x.iv),'Kite raw quote lacks IV. Current adapter may return zero for unavailable IV; zero is not accepted.'),
    field('Delta / gamma / theta / vega',s?.ivOrigin==='provider'?'API':'Calculated',x=>[x.delta,x.gamma,x.theta,x.vega].every(finite)&&positive(x.iv),'All four fields must be present; model validity not certified.'),
    staticRow('Total OI PCR','Calculated',!s?'Not checked':metrics?.pcr!=null?'Calculated':'Missing',metrics?.pcr!=null?metrics.pcr.toFixed(3)+' · returned strikes only':'Needs complete CE/PE OI and nonzero CE denominator.'),
    staticRow('Volume PCR','Calculated',!s?'Not checked':volume!==null?'Calculated':'Missing',volume!==null?volume.toFixed(3)+' · cumulative session volume, returned contracts only.':'Requires complete contract identity, volume and nonzero CE denominator.'),
    staticRow('Fresh OI / reductions','Calculated',comparison?'Calculated':baseline?'Missing':'Not checked',comparison?'CE additions '+comparison.callAdds+' / reductions '+comparison.callReductions+'; PE additions '+comparison.putAdds+' / reductions '+comparison.putReductions+'. Snapshot difference, not classified writing.':'Use a newer same-provider, same-contract comparison in Signals.'),
    staticRow('OI walls / max pain','Calculated',!s?'Not checked':metrics?.maxPainVisible!=null?'Calculated':'Missing',metrics?.maxPainVisible!=null?'Visible max pain '+metrics.maxPainVisible+'; returned strikes only.':'Needs complete observed OI.'),
    staticRow('PCR velocity / concentration shifts','Calculated',timeline?.velocity!=null?'Calculated':!s?'Not checked':'Missing',timeline?.velocity!=null?'Velocity '+timeline.velocity.toFixed(4)+' / min; concentration changes are not identified position migration.':'Needs multiple ordered aligned snapshots with stable contract coverage.'),
    staticRow('Aligned spot / PCR changes','Calculated',timeline?.spotReturn!=null?'Calculated':!s?'Not checked':'Missing',timeline?.spotReturn!=null?'Spot return '+timeline.spotReturn.toFixed(4)+'% across the latest aligned snapshot interval; descriptive only.':'Requires timestamped and aligned spot and option snapshots.'),
    staticRow('Futures correlation','Calculated','Not exposed','Requires synchronized futures observations and historical windows.'),
    staticRow('Combined CE+PE displayed-book valuation','Calculated',!s?'Not checked':pair?'Calculated':'Missing',pair?'One lot: buy '+pair.entry.toFixed(2)+' / sell '+pair.exit.toFixed(2)+' points; excludes fees and fill risk.':'Needs same-strike equal lot sizes, valid depth, quote age ≤30s and leg skew ≤2s. Not a fill guarantee.'),
    staticRow('Positioning stress','Inferred','Not implemented','Research hypothesis only; seller identity and hedges unknown.'),
    staticRow('Expired option history / depth archive','API','Not checked','Audit existing archives and provider entitlements separately.'),
    staticRow('Live stream / subscription entitlement','API','Not checked','REST quote reception does not certify WebSocket subscription, permission, latency or continuity.'),
    staticRow('Actual seller entry / dealer hedge','Unavailable','Unavailable','Cannot establish from public aggregate chain data.'),
    staticRow('Net expectancy / target probability','Calculated','Not implemented','Requires validated outcomes, costs, realistic fills and out-of-sample tests.'),
  ];
}
