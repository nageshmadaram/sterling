import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import * as analytics from './historicalAnalytics';
import {compareHistoricalFutures,validHistoricalCandles} from './historicalAnalytics';
import {HistoricalStudies} from './HistoricalStudies';
import type {HistoricalSnapshot} from './types';
const stamp=Date.parse('2026-11-17T09:15:00+05:30');
const candle=(asof_ms:number,close=100,oi=200)=>({asof_ms,open:close,high:close,low:close,close,volume:50,oi});
const near:HistoricalSnapshot={id:'a',kind:'historical_oi',provider:'dhan',underlying:'NIFTY',exchange:'NFO',source:'authenticated_broker_historical_oi',asof_ms:stamp+900000,coverage:'returned_candles_only_no_interpolation',contract:'DHAN-NFO-1',contract_kind:'future',contract_expiry:'2026-11-26',contract_right:'XX',contract_strike:null,interval:'15minute',from_date:'2026-11-17',to_date:'2026-11-17',iv:null,candles:[candle(stamp),candle(stamp+900000,102,300)]};
const far:HistoricalSnapshot={...near,id:'b',contract:'DHAN-NFO-2',contract_expiry:'2026-12-31',candles:[candle(stamp,105,300),candle(stamp+900000,108,600)]};
afterEach(()=>{cleanup();vi.restoreAllMocks();});
it('orders expiries and calculates exact shared candle spreads and reported OI shares',()=>{
 const result=compareHistoricalFutures(far,near)!;expect(result.near.id).toBe('a');expect(result.rows).toHaveLength(2);expect(result.rows[0]).toMatchObject({spread:5,deferredOiShare:60});expect(result.rows[0].spreadPct).toBeCloseTo(5,10);expect(result.rows[1].spread).toBe(6);
});
it('never matches nearby times or fills absent intervals',()=>{
 const result=compareHistoricalFutures(near,{...far,candles:[candle(stamp+1),far.candles[1]]})!;expect(result.rows.map(c=>c.asof_ms)).toEqual([stamp+900000]);expect(result.unmatchedNear).toBe(1);expect(result.unmatchedFar).toBe(1);
});
it.each([{provider:'upstox'},{interval:'day'},{underlying:'BANKNIFTY'},{exchange:'BFO'},{contract_kind:'option'},{contract_expiry:'2026-11-26'},{contract_expiry:'2026-02-31'},{contract_right:undefined},{contract_strike:100},{contract:near.contract}])('rejects incompatible or unverified metadata %j',edit=>{
 expect(compareHistoricalFutures(near,{...far,...edit} as HistoricalSnapshot)).toBeNull();
});
it('withholds an OI share for zero OI and rejects unsafe total arithmetic',()=>{
 expect(compareHistoricalFutures({...near,candles:[candle(stamp,100,0)]},{...far,candles:[candle(stamp,105,0)]})!.rows[0].deferredOiShare).toBeNull();expect(compareHistoricalFutures({...near,candles:[candle(stamp,100,Number.MAX_SAFE_INTEGER)]},far)).toBeNull();
});
it('rejects duplicate, unordered, future or nonfinite candle values',()=>{
 for(const rows of [[near.candles[0],near.candles[0]],[...near.candles].reverse(),[candle(Date.now()+1e6)],[candle(stamp,NaN)],[candle(stamp,100,-1)]])expect(validHistoricalCandles(rows)).toBe(false);
});
it('plots separate historical measures and exposes only compatible futures choices',()=>{
 render(<HistoricalStudies snapshot={near} candidates={[near,far,{...far,id:'option',contract_kind:'option'}]} selectedTime={stamp}/>);expect(screen.getByRole('img',{name:'Historical contract open interest'})).toBeInTheDocument();
 screen.getByText('Compare historical futures expiries').closest('details')!.open=true;fireEvent.change(screen.getByLabelText('Second futures history'),{target:{value:'b'}});expect(screen.getByRole('table',{name:/Exactly matched/})).toHaveTextContent('60');expect(screen.getByRole('status')).toHaveTextContent('2 exactly matched candles');
});
it('shows chart gaps as separate path segments and keeps a single candle finite',()=>{
 const one={...near,candles:[near.candles[0]]};const view=render(<HistoricalStudies snapshot={one} candidates={[]} selectedTime={stamp}/>);expect(view.container.innerHTML).not.toMatch(/NaN|Infinity/);expect(view.container.querySelector('circle')).toHaveAttribute('cx','320');
 view.rerender(<HistoricalStudies snapshot={{...near,candles:[near.candles[0],candle(stamp+1800000)]}} candidates={[]} selectedTime={stamp}/>);expect(view.container.querySelector('path')!.getAttribute('d')!.match(/M/g)).toHaveLength(2);
});

it('moves the candle marker without recalculating an unchanged futures pair',()=>{
 const calculate=vi.spyOn(analytics,'compareHistoricalFutures');const candidates=[near,far];const view=render(<HistoricalStudies snapshot={near} candidates={candidates} selectedTime={stamp}/>);screen.getByText('Compare historical futures expiries').closest('details')!.open=true;fireEvent.change(screen.getByLabelText('Second futures history'),{target:{value:'b'}});const calls=calculate.mock.calls.length;expect(calls).toBeGreaterThan(0);
 view.rerender(<HistoricalStudies snapshot={near} candidates={candidates} selectedTime={stamp+900000}/>);expect(calculate).toHaveBeenCalledTimes(calls);expect(view.container.querySelector('circle')).toHaveAttribute('cx','616');
});
