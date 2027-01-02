import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {SignalCard} from './SignalCard';
import type {BoardSignal} from '../../components/kite/board/boardTypes';
const row:BoardSignal={id:'source-1',engine:'supertrend',underlying:'NIFTY',instrument:{symbol:'NIFTY24DEC24000CE',exchange:'NFO',kind:'option',optionType:'CE',quoteKey:null,expiry:'2026-12-24'},direction:'long',status:'running',atMs:Date.UTC(2026,11,18,4,0),levels:{ltp:0,entry:123.5,stop:100,trail:110,target:null,exit:null},sizing:{quantity:null,lots:null,atRiskInr:null,deployedInr:null},score:null,reason:null,sections:[],exitProgress:'1/3 red'};
afterEach(cleanup);
it('keeps real zero, absent target and exit-rule progress distinct',()=>{
 render(<SignalCard row={row} expanded={false} onExpand={()=>{}} nowMs={row.atMs!}/>);
 expect(screen.getByText('₹0.00')).toBeVisible();expect(screen.getByLabelText('Target: Unavailable')).toHaveTextContent('—');expect(screen.getByText('Exit rule: 1/3 red')).toBeVisible();expect(screen.queryByText(/Realised exit/)).toBeNull();
});
it('does not invoke a transaction or detail from the card body',()=>{
 const order=vi.fn(),detail=vi.fn(),expand=vi.fn();render(<SignalCard row={row} expanded={false} onExpand={expand} onDetail={detail} actions={<button onClick={order}>Review order</button>} nowMs={row.atMs!}/>);
 fireEvent.click(screen.getByRole('article'));expect(order).not.toHaveBeenCalled();expect(detail).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Detail'}));expect(detail).toHaveBeenCalledTimes(1);expect(order).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Expand details'}));expect(expand).toHaveBeenCalledTimes(1);expect(order).not.toHaveBeenCalled();
});
it('renders exact source trail and recorded exit without deriving missing values',()=>{
 render(<SignalCard row={{...row,historical:true,levels:{...row.levels,exit:118.2}}} expanded onExpand={()=>{}} nowMs={row.atMs!}/>);
 expect(screen.getByText('Recorded')).toBeVisible();expect(screen.getByText('Realised exit: 118.20')).toBeVisible();expect(screen.getByText('110.00')).toBeVisible();expect(within(screen.getByRole('article')).getByRole('button',{name:'Collapse details'})).toHaveAttribute('aria-expanded','true');
});
it('strips weekly and monthly NSE expiry digits from option titles',()=>{
 render(<SignalCard row={{...row,underlying:'NIFTY 50',instrument:{...row.instrument,symbol:'NIFTY2710525300CE'}}} expanded={false} onExpand={()=>{}} nowMs={row.atMs!}/>);
 expect(screen.getByRole('heading',{name:'NIFTY 25300 CE'})).toBeVisible();
});
it('keeps LTP top-right on closed trades with live quote, puts exit price on Line 2, and omits hit SL from Line 3',()=>{
 render(<SignalCard row={{...row,status:'ended',levels:{ltp:73.0,entry:84.65,stop:67.72,trail:null,target:118.51,exit:67.72}}} expanded onExpand={()=>{}} nowMs={row.atMs!}/>);
 expect(screen.getByText('LTP')).toBeVisible();
 expect(screen.getByText('(−11.65)')).toBeVisible();
 expect(screen.getByText('STOPPED ₹67.72')).toBeVisible();
 expect(screen.queryByText('SL ₹67.72')).toBeNull();
 expect(screen.queryByText('Live ₹73.00')).toBeNull();
 expect(screen.getByText('TGT ₹118.51')).toBeVisible();
 expect(screen.getByText('Live LTP')).toBeVisible();
});
it('falls back to EXIT top-right when a closed trade has no live LTP',()=>{
 render(<SignalCard row={{...row,status:'ended',levels:{ltp:0,entry:84.65,stop:67.72,trail:null,target:118.51,exit:67.72}}} expanded={false} onExpand={()=>{}} nowMs={row.atMs!}/>);
 expect(screen.getByText('EXIT')).toBeVisible();
 expect(screen.getByText('₹67.72')).toBeVisible();
 expect(screen.getByText('STOPPED ₹67.72')).toBeVisible();
});
it('shows trailing stop (TSL) on Line 3 when it differs from hard SL',()=>{
 render(<SignalCard row={row} expanded={false} onExpand={()=>{}} nowMs={row.atMs!}/>);
 expect(screen.getByText('LTP')).toBeVisible();
 expect(screen.getByText('TSL ₹110.00')).toBeVisible();
});
