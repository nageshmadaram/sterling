import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {OrderHistoryRow} from '../OrderHistoryRow';
import {AuctionsSection} from '../PortfolioPane';
import {SipPane,OrdersPane} from '../OrdersPane';
import {useEditionStore} from '../../../studio/editionStore';
const state=vi.hoisted(()=>({read:{data:undefined as unknown,error:null as null|{status:number},isLoading:false,isFetching:false,refetch:vi.fn()},fills:{data:[] as unknown,error:null as null|{status:number},isLoading:false,isFetching:false,refetch:vi.fn()},cancel:vi.fn(),cancelOrder:vi.fn(),orders:{data:[] as any[],error:null as null|{status:number},refetch:vi.fn()}}));
vi.mock('../../../hooks/useKite',async original=>({...await original<typeof import('../../../hooks/useKite')>(),useKiteOrders:()=>state.orders,useCancelKiteOrder:()=>({mutate:state.cancelOrder,isPending:false}),useKiteOrderHistory:()=>state.read,useKiteOrderTrades:()=>state.fills,useKiteAuctions:()=>state.read,useKiteMfSips:()=>state.read,useCancelKiteMfSip:()=>({mutate:state.cancel,isPending:false,error:null})}));
beforeEach(()=>{state.read.data=undefined;state.read.error=null;state.read.isLoading=false;state.read.isFetching=false;state.read.refetch.mockClear();state.fills.data=[];state.fills.error=null;state.fills.isLoading=false;state.cancel.mockClear();state.cancelOrder.mockClear();state.orders.data=[];state.orders.error=null;sessionStorage.clear();useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));});
afterEach(()=>{cleanup();vi.restoreAllMocks();});
function history(){return <table><tbody><OrderHistoryRow orderId="o1" colSpan={8}/></tbody></table>;}
it('keeps status history and fills independent; loading and failed reads never imply empty',()=>{
 state.read.isLoading=true;const view=render(history());expect(screen.getByRole('region',{name:'Status history'})).toHaveTextContent('Loading Status history');expect(screen.getByRole('region',{name:'Order fills'})).toHaveTextContent('No fills.');expect(screen.queryByText('No status history.')).not.toBeInTheDocument();
 state.read.isLoading=false;state.read.error={status:503};view.rerender(history());fireEvent.click(within(screen.getByRole('region',{name:'Status history'})).getByRole('button',{name:'Retry'}));expect(state.read.refetch).toHaveBeenCalledTimes(1);expect(screen.queryByText('No status history.')).not.toBeInTheDocument();
 state.read.error=null;state.read.data=[];view.rerender(history());expect(screen.getByText('No status history.')).toBeInTheDocument();
});
it('keeps original status timestamps and fill quantities/prices in source order',()=>{
 state.read.data=[{status:'OPEN',order_timestamp:'2026-07-11 09:15:01'},{status:'COMPLETE',order_timestamp:'2026-07-11 09:15:03'}];state.fills.data=[{quantity:10,average_price:1500.5,fill_timestamp:'2026-07-11 09:15:03'}];render(history());expect(screen.getAllByRole('listitem').map(x=>x.textContent)).toEqual(['OPEN2026-07-11 09:15:01','COMPLETE2026-07-11 09:15:03','10 @ 1500.502026-07-11 09:15:03']);
});
it.each([401,403])('hides saved history/fills on denied %s without changing cached records',status=>{
 const cached=[{status:'PRIVATE',order_timestamp:'saved'}];state.read.data=cached;state.read.error={status};state.fills.data=[{quantity:10,average_price:1500.5}];state.fills.error={status};render(history());expect(screen.getAllByRole('alert')).toHaveLength(2);expect(screen.queryByText('PRIVATE')).not.toBeInTheDocument();expect(screen.queryByRole('list')).not.toBeInTheDocument();expect(screen.queryByRole('button')).not.toBeInTheDocument();expect(state.read.data).toBe(cached);
});
it('retains saved records on a temporary error with an explicit stale warning',()=>{
 state.read.data=[{status:'OPEN',order_timestamp:'saved'}];state.read.error={status:503};render(history());expect(screen.getByRole('alert')).toHaveTextContent('Showing saved records');expect(screen.getByText('OPEN')).toBeInTheDocument();
});
it('preserves a broker auction quantity without integer rounding and does not invent a missing price',()=>{state.read.data=[{tradingsymbol:'BROKER-CONTRACT',exchange:'NSE',auction_number:'schema-only',quantity:1.5}];render(<AuctionsSection/>);expect(screen.getByText('1.5')).toBeInTheDocument();expect(screen.getByText('—')).toBeInTheDocument();});
it('does not invent a zero fill when observed fields are missing',()=>{state.read.data=[];state.fills.data=[{}];render(history());expect(screen.getByText('— @ —')).toBeInTheDocument();});
for(const [name,Pane] of [['Auctions',AuctionsSection],['SIPs',SipPane]] as const){
 it(`${name}: distinguishes malformed, empty and denied responses`,()=>{state.read.data={};const view=render(<Pane/>);expect(screen.getByRole('alert')).toHaveTextContent(`${name} unavailable`);state.read.data=[];view.rerender(<Pane/>);expect(screen.getByText(`No ${name.toLowerCase()==='sips'?'SIPs':name.toLowerCase()}.`)).toBeInTheDocument();state.read.error={status:403};state.read.data=[{tradingsymbol:'PRIVATE'}];view.rerender(<Pane/>);expect(screen.getByRole('alert')).toHaveTextContent('Access unavailable');expect(screen.queryByText('PRIVATE')).not.toBeInTheDocument();});
}
it('SIP cancellation keeps the exact native ID and dismisses without mutation',()=>{
 state.read.data=[{sip_id:'SIP-1',fund:'Axis Bluechip Fund',amount:1000,frequency:'monthly',instalments:12,status:'active'}];render(<SipPane/>);expect(screen.getByText('₹1,000')).toBeInTheDocument();fireEvent.click(screen.getByRole('button',{name:'Cancel'}));fireEvent.click(screen.getByRole('button',{name:'Keep SIP'}));expect(state.cancel).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Cancel'}));fireEvent.click(screen.getByRole('button',{name:'Cancel SIP'}));expect(state.cancel).toHaveBeenCalledWith('SIP-1');
});
it('closes an unsubmitted SIP confirmation when access fails or the source record disappears',()=>{
 state.read.data=[{sip_id:'SIP-1',fund:'Axis Bluechip Fund'}];const view=render(<SipPane/>);fireEvent.click(screen.getByRole('button',{name:'Cancel'}));expect(screen.getByRole('alertdialog')).toBeInTheDocument();state.read.error={status:403};view.rerender(<SipPane/>);expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();expect(state.cancel).not.toHaveBeenCalled();state.read.error=null;view.rerender(<SipPane/>);fireEvent.click(screen.getByRole('button',{name:'Cancel'}));state.read.data=[];view.rerender(<SipPane/>);expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();expect(state.cancel).not.toHaveBeenCalled();
});
it('Current keeps its original history and empty-auction behavior',()=>{useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}}));const view=render(history());expect(screen.getByText('No history yet.')).toBeInTheDocument();view.unmount();state.read.data=[];render(<AuctionsSection/>);expect(screen.queryByText('Auctions')).not.toBeInTheDocument();});

it('order cancellation submits its existing ID/variety only after confirmation',()=>{
 state.orders.data=[{order_id:'native-order',status:'OPEN',tradingsymbol:'BETA',quantity:10,transaction_type:'SELL',exchange:'NSE',variety:'regular'}];render(<OrdersPane/>);fireEvent.click(screen.getByRole('button',{name:'Cancel'}));expect(screen.getByRole('alertdialog')).toHaveTextContent('SELL 10 BETA');fireEvent.click(screen.getByRole('button',{name:'Keep order'}));expect(state.cancelOrder).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Cancel'}));fireEvent.click(screen.getByRole('button',{name:'Cancel order'}));expect(state.cancelOrder).toHaveBeenCalledWith({id:'native-order',variety:'regular'});
});
it('closes an unsubmitted order confirmation if its broker status changes',()=>{
 const order={order_id:'native-order',status:'OPEN',tradingsymbol:'BETA',quantity:10,transaction_type:'SELL',exchange:'NSE',variety:'regular'};state.orders.data=[order];const view=render(<OrdersPane/>);fireEvent.click(screen.getByRole('button',{name:'Cancel'}));expect(screen.getByRole('alertdialog')).toBeInTheDocument();state.orders.data=[{...order,status:'COMPLETE'}];view.rerender(<OrdersPane/>);expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();expect(state.cancelOrder).not.toHaveBeenCalled();
});
