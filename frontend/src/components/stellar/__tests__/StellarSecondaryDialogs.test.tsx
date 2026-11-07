import {useState} from 'react';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {KitePortfolioAnalyticsModal} from '../../kite/KitePortfolioAnalyticsModal';
import {KiteSettingsPopover} from '../../kite/KiteSettingsPopover';
import {ModifyOrderModal} from '../../kite/ModifyOrderModal';

const h=vi.hoisted(()=>({stellar:true,modify:vi.fn()}));
vi.mock('../useStellarTheme',()=>({useStellarTheme:()=>h.stellar}));
vi.mock('../../../hooks/useKite',()=>({useModifyKiteOrder:()=>({mutate:h.modify,isPending:false}),useKiteAccounts:()=>({data:{active_id:'paper',accounts:[{id:'paper',is_paper:true}]}})}));
beforeEach(()=>{localStorage.clear();sessionStorage.clear();h.stellar=true;h.modify.mockClear();});
afterEach(()=>{cleanup();vi.restoreAllMocks();});
const client=()=>new QueryClient({defaultOptions:{queries:{retry:false}}});
it('keeps real analytics calculations inside a portalled focus-managed Stellar dialog',()=>{
  function Analytics(){const [open,setOpen]=useState(false);return <div className="stellar-app"><button onClick={()=>setOpen(true)}>Analyze</button>{open&&<KitePortfolioAnalyticsModal view="positions" positions={[{tradingsymbol:'INFY',pnl:30,realised:5,unrealised:25}]} holdings={[]} onClose={()=>setOpen(false)}/>}</div>;}
  render(<Analytics/>);const opener=screen.getByRole('button',{name:'Analyze'});opener.focus();fireEvent.click(opener);
  const dialog=screen.getByRole('dialog',{name:'Positions analytics'});expect(dialog.closest('.stellar-app')).toBeNull();expect(dialog).toHaveTextContent('+30.00');
  fireEvent.keyDown(document,{key:'Escape'});expect(screen.queryByRole('dialog')).toBeNull();expect(opener).toHaveFocus();
});
it('preserves display settings controls and avoids another workspace switch in Stellar',()=>{
  render(<QueryClientProvider client={client()}><KiteSettingsPopover onClose={()=>{}}/></QueryClientProvider>);
  expect(screen.getByRole('dialog',{name:'Display settings'})).toBeInTheDocument();const checkbox=screen.getByRole('checkbox',{name:'Show exchange badge'});
  const initial=(checkbox as HTMLInputElement).checked;fireEvent.click(checkbox);expect((checkbox as HTMLInputElement).checked).toBe(!initial);
  expect(screen.queryByRole('button',{name:/Switch workspace/i})).toBeNull();
});
it('keeps a quantity draft but enforces the refreshed reduction limit through the original submit guard',()=>{
  const order={order_id:'o1',variety:'regular',tradingsymbol:'INFY',exchange:'NSE',quantity:10,price:1500,order_type:'LIMIT',validity:'DAY'};
  const view=render(<ModifyOrderModal order={order} onClose={()=>{}}/>);
  fireEvent.change(screen.getByRole('spinbutton',{name:/Quantity/}),{target:{value:'6'}});
  view.rerender(<ModifyOrderModal order={{...order,quantity:4}} onClose={()=>{}}/>);
  expect(screen.getByRole('spinbutton',{name:/Quantity/})).toHaveValue(6);
  fireEvent.click(screen.getByRole('button',{name:'Modify'}));expect(h.modify).not.toHaveBeenCalled();expect(screen.getByText('Quantity can only be reduced, not increased above 4')).toBeInTheDocument();
  fireEvent.change(screen.getByRole('spinbutton',{name:/Quantity/}),{target:{value:'3'}});fireEvent.click(screen.getByRole('button',{name:'Modify'}));
  expect(h.modify).toHaveBeenCalledWith(expect.objectContaining({id:'o1',quantity:3,price:1500}),expect.anything());
});
it('retains the classic analytics and settings frame outside Stellar',()=>{
  h.stellar=false;render(<KitePortfolioAnalyticsModal view="holdings" holdings={[]} positions={[]} onClose={()=>{}}/>);
  expect(screen.queryByRole('dialog')).toBeNull();expect(screen.getByText('Holdings analytics')).toBeInTheDocument();
});
