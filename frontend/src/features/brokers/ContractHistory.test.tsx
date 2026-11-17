import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {ContractHistory} from './ContractHistory';
const api=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../utils/api',()=>({api}));
const id='BRK-'+ '1'.repeat(24);
const expiry=new Date(Date.now()+10*86400000).toISOString().slice(0,10);
const row={contract:'DHAN-NFO-51000',expiry,right:'XX',strike:null,lot_size:50};
const response=()=>({owner_id:'alice',account_id:id,broker:'dhan',underlying:'NIFTY',exchange:'NFO',kind:'future',expiry:null,contracts:[row]});
const saved=vi.fn(async(fn:()=>Promise<unknown>)=>{await fn();return true;});
const props={ownerId:'alice',accountId:id,providerId:'dhan',underlying:'NIFTY',exchange:'NFO' as const,apiBase:'/api/v1/brokers/research',allowed:true,blocked:false,onSave:saved};
beforeEach(()=>{vi.clearAllMocks();api.get.mockResolvedValue(response());api.post.mockResolvedValue({});});
afterEach(cleanup);
function show(){const view=render(<ContractHistory {...props}/>);screen.getByText('Find a contract and save historical OI').closest('details')!.open=true;return view;}
it('looks up and saves the explicit verified contract, without requiring a capture',async()=>{
 show();expect(api.get).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Find verified contracts'}));
 await screen.findByText(/1 currently listed contracts verified/);
 fireEvent.change(screen.getByLabelText('Verified research contract'),{target:{value:row.contract}});
 fireEvent.change(screen.getByLabelText('Contract OI from'),{target:{value:'2026-01-01'}});fireEvent.change(screen.getByLabelText('Contract OI to'),{target:{value:'2026-01-02'}});
 fireEvent.click(screen.getByRole('button',{name:'Fetch and save contract OI'}));
 await waitFor(()=>expect(api.post).toHaveBeenCalledWith(props.apiBase+'/contract-history',{account_id:id,underlying:'NIFTY',exchange:'NFO',kind:'future',contract:row.contract,expiry,right:'XX',strike:null,interval:'day',from_date:'2026-01-01',to_date:'2026-01-02'}));
});
it('rejects a different owner or provider before admitting contracts',async()=>{
 api.get.mockResolvedValue({...response(),owner_id:'bob'});show();fireEvent.click(screen.getByRole('button',{name:'Find verified contracts'}));await screen.findByRole('alert');expect(screen.queryByLabelText('Verified research contract')).not.toBeInTheDocument();
});
it('clears the previous lookup when kind or expiry changes',async()=>{
 show();fireEvent.click(screen.getByRole('button',{name:'Find verified contracts'}));await screen.findByLabelText('Verified research contract');
 fireEvent.change(screen.getByLabelText('Contract type'),{target:{value:'option'}});expect(screen.queryByLabelText('Verified research contract')).not.toBeInTheDocument();expect(screen.getByLabelText('Contract lookup expiry (required)')).toBeRequired();
});
it('disables provider actions when authority or venue is unavailable',()=>{
 const view=show();view.rerender(<ContractHistory {...props} allowed={false}/>);expect(screen.getByRole('button',{name:'Find verified contracts'})).toBeDisabled();expect(api.get).not.toHaveBeenCalled();
});
it('ignores an old lookup that resolves after the account changes',async()=>{
 let resolve!:(v:ReturnType<typeof response>)=>void;api.get.mockImplementation(()=>new Promise(r=>{resolve=r;}));const view=show();fireEvent.click(screen.getByRole('button',{name:'Find verified contracts'}));
 view.rerender(<ContractHistory {...props} accountId={'BRK-'+ '2'.repeat(24)}/>);resolve(response());await waitFor(()=>expect(screen.queryByLabelText('Verified research contract')).not.toBeInTheDocument());
});
