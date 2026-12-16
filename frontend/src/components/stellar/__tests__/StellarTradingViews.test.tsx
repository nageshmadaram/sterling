import {cleanup, fireEvent, render, screen, within} from '@testing-library/react';
import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {OrdersPane} from '../../kite/OrdersPane';
import {PositionsPane} from '../../kite/PositionsPane';
import {PortfolioPane} from '../../kite/PortfolioPane';
import {AlertsPane} from '../../kite/AlertsPane';
import {GttPane} from '../../kite/GttPane';
import {FundsPane} from '../../kite/FundsPane';
import {BidsPane} from '../../kite/BidsPane';

const h = vi.hoisted(() => ({stellar:true, orders:{} as any, positions:{} as any, holdings:{} as any, alerts:{} as any, gtt:{} as any, margins:{} as any, ipos:{} as any, accounts:{} as any, cancel:vi.fn(), retry:vi.fn()}));
vi.mock('../useStellarTheme', () => ({useStellarTheme: () => h.stellar}));
vi.mock('../../../hooks/useKite', () => ({
  useKiteOrders: () => h.orders, useKitePositions: () => h.positions, useKiteHoldings: () => h.holdings,
  useKiteAlerts: () => h.alerts, useKiteAlertHistory: () => ({data:[]}), useKiteGtts: () => h.gtt,
  useKiteMargins: () => h.margins, useKiteAccounts: () => h.accounts,
  useKiteIPOs: () => h.ipos, useKiteAuctions: () => ({data:[]}), useKiteCorporateActions: () => ({data:[]}),
  useKiteLtp: () => ({data:undefined}), useKiteQuote: () => ({data:undefined}), useKiteWatchlist: () => ({add:vi.fn()}),
  useCancelKiteOrder: () => ({mutate:h.cancel}), usePlaceKiteOrder: () => ({mutate:vi.fn()}), useConvertKitePosition: () => ({mutate:vi.fn()}),
  useKiteMfSips: () => ({data:[]}), useCancelKiteMfSip: () => ({mutate:vi.fn()}), useInitiateHoldingsAuth: () => ({mutate:vi.fn()}),
}));
vi.mock('../../kite/EnginePositionsPane', () => ({EnginePositionsPane: () => null}));
vi.mock('../../kite/KitePortfolioAnalyticsModal', () => ({KitePortfolioAnalyticsModal: () => null}));
vi.mock('../../kite/KiteSettingsPopover', () => ({KiteSettingsPopover: () => null}));
vi.mock('../../kite/OrderHistoryRow', () => ({OrderHistoryRow: ({orderId}: any) => <tr><td>History {orderId}</td></tr>}));
vi.mock('../../kite/ModifyOrderModal', () => ({ModifyOrderModal: ({order}: any) => <div role="dialog" data-current-limit={order.quantity}>Modify {order.order_id}</div>}));
vi.mock('../../kite/CreateAlertModal', () => ({CreateAlertModal: () => <div role="dialog">New alert form</div>}));
vi.mock('../../kite/EditAlertModal', () => ({EditAlertModal: ({alert}: any) => <div role="dialog">Editing {alert.uuid}</div>}));
vi.mock('../../kite/CreateGttModal', () => ({CreateGttModal: () => <div role="dialog">New GTT form</div>}));
vi.mock('../../kite/GttOptionsModal', () => ({GttOptionsModal: ({gtt}: any) => <div role="dialog">GTT {gtt.id}</div>}));

const order = {order_id:'o1',tradingsymbol:'INFY',exchange:'NSE',quantity:4,filled_quantity:0,product:'CNC',status:'OPEN',transaction_type:'BUY',variety:'regular',average_price:100};
beforeEach(() => {
  localStorage.clear(); sessionStorage.clear(); vi.clearAllMocks(); h.stellar = true;
  h.orders = {data:[order,{...order,order_id:'o2',tradingsymbol:'TCS',status:'COMPLETE'},{...order,order_id:'o3',tradingsymbol:'SBIN',status:'REJECTED'}],dataUpdatedAt:Date.now(),refetch:h.retry};
  h.positions = {data:{net:[{tradingsymbol:'INFY',exchange:'NSE',product:'CNC',quantity:2,average_price:100,last_price:110,pnl:20}],day:[]},dataUpdatedAt:Date.now(),refetch:h.retry};
  h.holdings = {data:[{tradingsymbol:'TCS',exchange:'NSE',quantity:2,average_price:100,last_price:110,pnl:20,day_change:2,day_change_percentage:1}],refetch:h.retry};
  h.alerts = {data:[{uuid:'a1',name:'INFY above 100',status:'enabled'},{uuid:'a2',name:'TCS below 200',status:'disabled'}],refetch:h.retry};
  h.gtt = {data:[{id:1,status:'active',type:'single',condition:{tradingsymbol:'INFY'}}],refetch:h.retry};
  h.margins = {data:{equity:{net:100,available:{cash:100,collateral:0},utilised:{debits:50,liquid_collateral:0}}},isLoading:false,isFetching:false,dataUpdatedAt:Date.now(),refetch:h.retry};
  h.ipos = {data:[{symbol:'ISSUE',name:'Example issue',status:'Apply'}],refetch:h.retry};
  h.accounts = {data:{active_id:'p1',accounts:[{id:'p1',is_paper:true}]}};
});
afterEach(() => {cleanup(); vi.restoreAllMocks();});
function show(node: React.ReactNode) {
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  return {...render(<QueryClientProvider client={client}>{node}</QueryClientProvider>),client};
}
it('filters order snapshots locally, resets empty results and retains the status summary', () => {
  show(<OrdersPane/>);
  expect(screen.getByLabelText('Order summary')).toHaveTextContent('Working1');
  expect(screen.getByLabelText('Order summary')).not.toHaveTextContent('All orders');
  expect(screen.getByRole('banner')).toHaveTextContent('Order ledger3');
  fireEvent.click(screen.getByRole('button',{name:'Working'}));
  expect(screen.getByRole('table')).toHaveTextContent('INFY'); expect(screen.getByRole('table')).not.toHaveTextContent('TCS');
  fireEvent.change(screen.getByRole('searchbox',{name:'Search orders'}),{target:{value:'TCS'}});
  expect(screen.getByText('No matching orders')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Clear filters'}));
  expect(screen.getByRole('table')).toHaveTextContent('TCS');
  expect(screen.getByLabelText('Order summary')).toHaveTextContent('Working1');
});
it('opens history by keyboard-accessible control and preserves order cancellation confirmation', () => {
  show(<OrdersPane/>);
  fireEvent.click(screen.getByRole('button',{name:'Order history for INFY o1'}));
  expect(screen.getByText('History o1')).toBeInTheDocument();
  const confirm = vi.spyOn(window,'confirm').mockReturnValue(false);
  fireEvent.click(screen.getByRole('button',{name:'Cancel'})); expect(h.cancel).not.toHaveBeenCalled();
  confirm.mockReturnValue(true);fireEvent.click(screen.getByRole('button',{name:'Cancel'}));
  expect(h.cancel).toHaveBeenCalledWith({id:'o1',variety:'regular'});
});
it('retains stale-target dismissal after rebuilding the order presentation', () => {
  const view = show(<OrdersPane/>); fireEvent.click(screen.getByRole('button',{name:'Modify'}));
  expect(screen.getByRole('dialog')).toHaveTextContent('o1');
  h.orders.data = [{...order,status:'COMPLETE'}];
  view.rerender(<QueryClientProvider client={new QueryClient()}><OrdersPane/></QueryClientProvider>);
  expect(screen.queryByRole('dialog')).toBeNull();
});
it('never calls a failed broker read an empty order book', () => {
  h.orders = {data:undefined,error:new Error('Offline'),refetch:h.retry}; show(<OrdersPane/>);
  expect(screen.getByRole('alert')).toHaveTextContent('unknown');expect(screen.queryByText('No orders in this book')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Retry orders'}));expect(h.retry).toHaveBeenCalledOnce();
});
it('keeps position search, selectable exposure and a working filtered-empty reset', () => {
  show(<PositionsPane/>);
  expect(screen.getByLabelText('Position summary')).toHaveTextContent('Open positions1');
  expect(screen.getByLabelText('Position summary')).not.toHaveTextContent('Selected');
  fireEvent.click(screen.getByLabelText('Select INFY CNC')); expect(screen.getByRole('button',{name:'Exit Selected (1)'})).toBeInTheDocument();
  fireEvent.change(screen.getByRole('textbox',{name:'Search positions'}),{target:{value:'absent'}});expect(screen.getByText('No matching positions')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Clear search'}));expect(screen.getByRole('table')).toHaveTextContent('INFY');
});
it('uses keyboard sorting in holdings and derives the summary from the existing holdings', () => {
  show(<PortfolioPane view="holdings"/>);expect(screen.getByLabelText('Holdings summary')).toHaveTextContent('Current value');
  fireEvent.click(screen.getByRole('button',{name:/^Instrument/}));
  expect(screen.getByRole('columnheader',{name:/Instrument/})).toHaveAttribute('aria-sort','ascending');
  fireEvent.change(screen.getByRole('textbox',{name:'Search holdings'}),{target:{value:'absent'}});expect(screen.getByText('No matching holdings')).toBeInTheDocument();
});
it('offers real alert filters and edit controls without inert selection checkboxes', () => {
  show(<AlertsPane/>);expect(screen.queryByRole('checkbox')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Disabled'}));expect(screen.getByRole('table')).not.toHaveTextContent('INFY above 100');
  fireEvent.click(screen.getByRole('button',{name:'TCS below 200'}));expect(screen.getByRole('dialog')).toHaveTextContent('a2');
});
it('distinguishes an unavailable alerts feed from an observed empty list', () => {
  h.alerts = {error:new Error('Offline'),refetch:h.retry};show(<AlertsPane/>);
  expect(screen.getByRole('alert')).toHaveTextContent('Alerts unavailable');expect(screen.queryByText('No price alerts')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Retry Alerts'}));expect(h.retry).toHaveBeenCalledOnce();
});
it('preserves live-account GTT restrictions and working paper options', () => {
  h.accounts.data.accounts[0].is_paper = false; const view = show(<GttPane/>);
  expect(screen.queryByRole('button',{name:'Options'})).toBeNull();expect(screen.queryByRole('button',{name:'Create new GTT'})).toBeNull();
  h.accounts.data.accounts[0].is_paper = true;
  view.rerender(<QueryClientProvider client={new QueryClient()}><GttPane/></QueryClientProvider>);
  fireEvent.click(screen.getByRole('button',{name:'Options'}));expect(screen.getByRole('dialog')).toHaveTextContent('GTT 1');
});
it('reports only observed margin values and provides working refresh without transfer stubs', () => {
  show(<FundsPane/>);expect(screen.getByLabelText('Equity margin summary')).toHaveTextContent('₹100');
  expect(screen.getByRole('meter',{name:'Equity margin utilisation'})).toHaveAttribute('aria-valuenow','33.33333333333333');
  expect(screen.getByText('Commodity margin unavailable')).toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'Add funds'})).toBeNull();expect(screen.queryByRole('button',{name:'Withdraw'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Refresh margins'}));expect(h.retry).toHaveBeenCalledOnce();
});
it('contains unavailable margin errors without fabricating segment balances', () => {
  h.margins = {error:new Error('Offline'),isLoading:false,isFetching:false,refetch:h.retry};show(<FundsPane/>);
  expect(screen.getByRole('alert')).toHaveTextContent('Balances are unknown');expect(screen.queryByText('₹0')).toBeNull();
});
it('filters reported issues and does not imply unsupported bid submission', () => {
  show(<BidsPane/>);expect(screen.getByRole('table')).toHaveTextContent('ISSUE');expect(screen.queryByRole('button',{name:'Apply'})).toBeNull();
  fireEvent.change(screen.getByRole('searchbox',{name:'Search IPO'}),{target:{value:'absent'}});expect(screen.getByText('No matching instruments')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('tab',{name:'Govt. securities'}));expect(screen.getByText(/does not receive an availability feed/)).toBeInTheDocument();
});
it('keeps the ordinary appearance on its existing presentation', () => {
  h.stellar = false;show(<OrdersPane/>);expect(screen.queryByLabelText('Order summary')).toBeNull();
  expect(screen.queryByRole('searchbox',{name:'Search orders'})).toBeNull();expect(within(screen.getByRole('tablist')).getByRole('tab',{name:'Orders'})).toBeInTheDocument();
});

it('does not claim empty positions or alerts after a cached-empty refresh fails', () => {
  h.positions = {data:{net:[],day:[]},error:new Error('Offline'),refetch:h.retry};
  const view=show(<PositionsPane/>);expect(screen.getByRole('alert')).toHaveTextContent('unknown');expect(screen.queryByText('No positions in this book')).toBeNull();
  view.unmount();h.alerts = {data:[],error:new Error('Offline'),refetch:h.retry};show(<AlertsPane/>);
  expect(screen.getByRole('alert')).toHaveTextContent('last known snapshot');expect(screen.queryByText('No price alerts')).toBeNull();
});

it('passes the refreshed order limit to an already open editor', () => {
  const view=show(<OrdersPane/>);fireEvent.click(screen.getByRole('button',{name:'Modify'}));
  expect(screen.getByRole('dialog')).toHaveAttribute('data-current-limit','4');
  h.orders.data=[{...order,quantity:2}];view.rerender(<QueryClientProvider client={view.client}><OrdersPane/></QueryClientProvider>);
  expect(screen.getByRole('dialog')).toHaveAttribute('data-current-limit','2');
});
it('provides position menu keyboard navigation, Escape and opener focus', () => {
  show(<PositionsPane onOpenInstrument={vi.fn()}/>);const opener=screen.getByRole('button',{name:'More actions for INFY'});opener.focus();fireEvent.keyDown(opener,{key:'ArrowDown'});
  const menu=screen.getByRole('menu',{name:'Actions for INFY'});expect(opener).toHaveAttribute('aria-expanded','true');expect(within(menu).getByRole('menuitem',{name:'Exit'})).toHaveFocus();
  fireEvent.keyDown(menu,{key:'End'});expect(within(menu).getByRole('menuitem',{name:'Technicals'})).toHaveFocus();
  fireEvent.keyDown(menu,{key:'Escape'});expect(screen.queryByRole('menu')).toBeNull();expect(opener).toHaveFocus();
});
it('shows the latest position detail and restores focus to its row action', () => {
  const view=show(<PositionsPane/>);const opener=screen.getByRole('button',{name:'More actions for INFY'});opener.focus();fireEvent.click(opener);fireEvent.click(screen.getByText(/^(?:ⓘ )?Info$/));
  expect(within(screen.getByRole('dialog',{name:'INFY'})).getByText('110.00')).toBeInTheDocument();
  h.positions.data={net:[{...h.positions.data.net[0],quantity:1,last_price:115,pnl:30}],day:[]};
  view.rerender(<QueryClientProvider client={view.client}><PositionsPane/></QueryClientProvider>);
  expect(within(screen.getByRole('dialog',{name:'INFY'})).getByText('115.00')).toBeInTheDocument();
  fireEvent.keyDown(document,{key:'Escape'});expect(opener).toHaveFocus();
});
it('dismisses an action menu when its position becomes a closed target', () => {
  const view=show(<PositionsPane/>);fireEvent.click(screen.getByRole('button',{name:'More actions for INFY'}));
  expect(screen.getByText(/^(?:↪ )?Exit$/)).toBeInTheDocument();
  h.positions.data={net:[{...h.positions.data.net[0],quantity:0}],day:[]};view.rerender(<QueryClientProvider client={view.client}><PositionsPane/></QueryClientProvider>);
  expect(screen.queryByRole('menu')).toBeNull();expect(screen.queryByText(/^(?:↪ )?Exit$/)).toBeNull();
});
it('clears transient position controls after the broker account changes', () => {
  const view=show(<PositionsPane/>);fireEvent.click(screen.getByLabelText('Select INFY CNC'));fireEvent.click(screen.getByRole('button',{name:'More actions for INFY'}));fireEvent.click(screen.getByText(/^(?:ⓘ )?Info$/));
  h.accounts={data:{active_id:'p2',accounts:[{id:'p2',is_paper:true}]}};view.rerender(<QueryClientProvider client={view.client}><PositionsPane/></QueryClientProvider>);
  expect(screen.queryByRole('dialog')).toBeNull();expect(screen.queryByRole('button',{name:'Exit Selected (1)'})).toBeNull();
});
