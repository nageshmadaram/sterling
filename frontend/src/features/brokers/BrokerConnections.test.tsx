import {render,screen,fireEvent,waitFor,cleanup,act} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {BrokerConnections} from './BrokerConnections';
import {validInventory,safeLoginUrl,type BrokerInventory} from './types';

const api=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),put:vi.fn(),patch:vi.fn(),delete:vi.fn()}));
vi.mock('../../utils/api',()=>({api}));
const account={id:'BRK-'+ '1'.repeat(24),broker:'upstox' as const,label:'Personal research',expected_client:'CLIENT1',broker_user:'',revision:1,status:'disconnected' as const,verified_at_ms:null,session_recheck_after_ms:null,credentials_saved:true,research_only:true as const};
const provider=(id:'upstox'|'fyers'|'dhan')=>({id,name:id==='fyers'?'FYERS':id==='dhan'?'Dhan':'Upstox',login:id==='dhan'?'access_token' as const:'oauth' as const,setup_url:'https://upstox.com/developer/api-documentation/authentication/',redirect_uri:'https://sterling.test/api/v1/brokers/oauth/'+id+'/callback',research_only:true as const});
let inventory:BrokerInventory;
beforeEach(()=>{vi.clearAllMocks();inventory={owner_id:'alice',permission:{enabled:true,revision:1,expires_at_ms:null},providers:[provider('upstox'),provider('fyers'),provider('dhan')],connections:[]};api.get.mockImplementation(async()=>structuredClone(inventory));});
afterEach(()=>{cleanup();vi.restoreAllMocks();});
function show(owner='alice'){
  const qc=new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}});
  return render(<QueryClientProvider client={qc}><BrokerConnections ownerId={owner}/></QueryClientProvider>);
}

it('keeps provider requests explicit and renders the empty account state',async()=>{
  show();await screen.findByText('Your next market view starts here.');
  expect(api.post).not.toHaveBeenCalled();expect(api.get).toHaveBeenCalledWith('/api/v1/brokers');
  expect(screen.getByRole('button',{name:'Add broker account'})).toBeEnabled();
});

it('binds inventory to the actual Sterling owner and hides mismatched records',async()=>{
  inventory.owner_id='bob';inventory.connections=[account];show();
  await screen.findByRole('alert');expect(screen.queryByText('Personal research')).not.toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'Add broker account'})).not.toBeInTheDocument();
});

it('submits credentials to the owned create route and clears sensitive inputs',async()=>{
  show();fireEvent.click(await screen.findByRole('button',{name:'Add broker account'}));
  fireEvent.change(screen.getByLabelText('Connection name'),{target:{value:'Personal research'}});
  fireEvent.change(screen.getByLabelText('Expected broker client ID'),{target:{value:'CLIENT1'}});
  fireEvent.change(screen.getByLabelText('Broker app key'),{target:{value:'synthetic-key'}});
  fireEvent.change(screen.getByLabelText('Broker app secret'),{target:{value:'synthetic-secret'}});
  api.post.mockImplementation(async()=>{inventory.connections=[account];return account;});
  fireEvent.click(screen.getByRole('button',{name:'Save account securely'}));
  await screen.findByText('Account saved. Connect below to verify its broker identity.');
  expect(api.post).toHaveBeenCalledWith('/api/v1/brokers',{broker:'upstox',label:'Personal research',expected_client:'CLIENT1',api_key:'synthetic-key',api_secret:'synthetic-secret'});
  expect(screen.queryByDisplayValue('synthetic-key')).not.toBeInTheDocument();expect(screen.queryByDisplayValue('synthetic-secret')).not.toBeInTheDocument();
});

it('keeps the validated OAuth continue link after the pending revision refresh',async()=>{
  inventory.connections=[account];api.post.mockImplementation(async()=>{inventory.connections=[{...account,revision:2,status:'login_pending'}];return {login_url:'https://api.upstox.com/v2/login/authorization/dialog?state=synthetic-state',connection_id:account.id,revision:2,expires_in_seconds:600};});
  show();fireEvent.click(await screen.findByRole('button',{name:'Prepare secure sign-in'}));
  const link=await screen.findByRole('link',{name:'Continue to Upstox'});await screen.findByText('Sign-in in progress');
  expect(link).toHaveAttribute('rel','noopener noreferrer');expect(screen.getByRole('link',{name:'Continue to Upstox'})).toBeVisible();
  expect(screen.getByRole('button',{name:'Prepare secure sign-in'})).toBeEnabled();
});

it('rejects unexpected login origins and never renders their link',async()=>{
  inventory.connections=[account];api.post.mockResolvedValue({connection_id:account.id,login_url:'https://attacker.test/steal'});
  show();fireEvent.click(await screen.findByRole('button',{name:'Prepare secure sign-in'}));
  await screen.findByRole('alert');expect(screen.queryByRole('link',{name:'Continue to Upstox'})).not.toBeInTheDocument();
});

it('keeps Dhan access-token input transient and separate from browser OAuth',async()=>{
  inventory.connections=[{...account,broker:'dhan'}];api.post.mockResolvedValue({});show();
  const field=await screen.findByLabelText('Dhan access token');fireEvent.change(field,{target:{value:'synthetic-dhan-token'}});
  fireEvent.click(screen.getByRole('button',{name:'Verify & connect'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/brokers/'+account.id+'/token',{revision:1,access_token:'synthetic-dhan-token'}));
  expect(field).toHaveValue('');expect(screen.queryByRole('button',{name:'Prepare secure sign-in'})).not.toBeInTheDocument();
});

it('does not offer reconnect when an account is archived, and preserves history access',async()=>{
  inventory.connections=[{...account,status:'archived',credentials_saved:false}];show();
  await screen.findByText('Archived · credentials removed');
  expect(screen.getByRole('button',{name:'Open saved research'})).toBeEnabled();expect(screen.queryByRole('button',{name:'Prepare secure sign-in'})).not.toBeInTheDocument();
});

it('does not reinterpret a missing broker grant as login permission',async()=>{
  inventory.permission.enabled=false;inventory.connections=[account];show();await screen.findByText('Multi-broker login needs permission.');
  expect(screen.getByRole('button',{name:'Add broker account'})).toBeDisabled();expect(screen.queryByRole('button',{name:'Prepare secure sign-in'})).not.toBeInTheDocument();
});

it('rejects malformed identities and non-broker navigation schemes',()=>{
  expect(validInventory(inventory)).toBe(true);
  expect(validInventory({...inventory,connections:[{...account,id:'KITE-foreign'}]})).toBe(false);
  for(const u of ['javascript:alert(1)','https://api.upstox.com.attacker.test/v2/login/authorization/dialog?state=x','https://api.upstox.com:999/v2/login/authorization/dialog?state=x'])expect(safeLoginUrl(u,'upstox')).toBe(false);
});

it('edits app credentials without offering a client-identity reassignment',async()=>{
  inventory.connections=[account];api.patch.mockImplementation(async()=>{inventory.connections=[{...account,label:'Renamed',revision:2}];return {};});show();
  fireEvent.click(await screen.findByRole('button',{name:'Edit connection'}));
  fireEvent.change(screen.getByLabelText('New connection name'),{target:{value:'Renamed'}});
  fireEvent.change(screen.getByLabelText('New broker app secret (leave blank to keep)'),{target:{value:'rotated-synthetic-secret'}});
  fireEvent.click(screen.getByRole('button',{name:'Save connection changes'}));
  await waitFor(()=>expect(api.patch).toHaveBeenCalledWith('/api/v1/brokers/'+account.id,{revision:1,label:'Renamed',api_secret:'rotated-synthetic-secret'}));
  expect(screen.queryByDisplayValue('rotated-synthetic-secret')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Expected broker client ID')).not.toBeInTheDocument();
});

it.each(['revoked','disconnected','new-attempt','expired'] as const)('removes a prepared sign-in link when %s',async change=>{
  const now=Date.now();vi.spyOn(Date,'now').mockReturnValue(now);
  inventory.connections=[account];
  api.post.mockImplementation(async()=>{
    inventory.connections=[{...account,revision:2,status:'login_pending'}];
    return {connection_id:account.id,revision:2,expires_in_seconds:600,login_url:'https://api.upstox.com/v2/login/authorization/dialog?state=synthetic-state'};
  });
  show();fireEvent.click(await screen.findByRole('button',{name:'Prepare secure sign-in'}));
  await screen.findByRole('link',{name:'Continue to Upstox'});
  if(change==='revoked')inventory.permission.enabled=false;
  if(change==='disconnected')inventory.connections=[{...account,revision:3}];
  if(change==='new-attempt')inventory.connections=[{...account,revision:3,status:'login_pending'}];
  if(change==='expired')vi.mocked(Date.now).mockReturnValue(now+600_001);
  fireEvent.click(screen.getByRole('button',{name:'Refresh status'}));
  await waitFor(()=>expect(screen.queryByRole('link',{name:'Continue to Upstox'})).not.toBeInTheDocument());
  vi.restoreAllMocks();
});

it('clears app credentials being edited when broker permission is revoked',async()=>{
  inventory.connections=[account];show();
  fireEvent.click(await screen.findByRole('button',{name:'Edit connection'}));
  fireEvent.change(screen.getByLabelText('New broker app secret (leave blank to keep)'),{target:{value:'unsaved-synthetic-secret'}});
  inventory.permission.enabled=false;
  fireEvent.click(screen.getByRole('button',{name:'Refresh status'}));
  await waitFor(()=>expect(screen.queryByRole('form',{name:'Edit broker connection'})).not.toBeInTheDocument());
  expect(screen.queryByDisplayValue('unsaved-synthetic-secret')).not.toBeInTheDocument();
});


it.each(['permission','revision','session'] as const)('clears unsaved new-account secrets across %s changes',async change=>{
  inventory.connections=[account];show();
  fireEvent.click(await screen.findByRole('button',{name:'Add broker account'}));
  fireEvent.change(screen.getByLabelText('Broker app key'),{target:{value:'unsaved-key'}});
  fireEvent.change(screen.getByLabelText('Broker app secret'),{target:{value:'unsaved-secret'}});
  if(change==='permission')inventory.permission.revision++;
  if(change==='revision')inventory.connections=[{...account,revision:2}];
  if(change==='session')inventory.connections=[{...account,status:'login_pending'}];
  fireEvent.click(screen.getByRole('button',{name:'Refresh status'}));
  await waitFor(()=>expect(screen.queryByDisplayValue('unsaved-secret')).not.toBeInTheDocument());
  expect(screen.queryByDisplayValue('unsaved-key')).not.toBeInTheDocument();
});

it.each(['revision','session'] as const)('clears a Dhan token draft across %s changes',async change=>{
  inventory.connections=[{...account,broker:'dhan'}];show();
  fireEvent.change(await screen.findByLabelText('Dhan access token'),{target:{value:'unsaved-token'}});
  inventory.connections=[{...account,broker:'dhan',revision:change==='revision'?2:1,status:change==='session'?'reconnect_required':'disconnected'}];
  fireEvent.click(screen.getByRole('button',{name:'Refresh status'}));
  await waitFor(()=>expect(screen.getByLabelText('Dhan access token')).toHaveValue(''));
});

it.each([0,601,NaN,1.5] as const)('rejects an unbounded login lifetime %s',async expires=>{
  inventory.connections=[account];api.post.mockResolvedValue({connection_id:account.id,revision:2,expires_in_seconds:expires,login_url:'https://api.upstox.com/v2/login/authorization/dialog?state=x'});
  show();fireEvent.click(await screen.findByRole('button',{name:'Prepare secure sign-in'}));
  await screen.findByRole('alert');expect(screen.queryByRole('link',{name:'Continue to Upstox'})).not.toBeInTheDocument();
});


it('expires the continuation on its timer without an inventory refresh',async()=>{
  vi.useFakeTimers({shouldAdvanceTime:true});
  inventory.connections=[account];api.post.mockImplementation(async()=>{
    inventory.connections=[{...account,revision:2,status:'login_pending'}];
    return {connection_id:account.id,revision:2,expires_in_seconds:1,login_url:'https://api.upstox.com/v2/login/authorization/dialog?state=x'};
  });
  show();fireEvent.click(await screen.findByRole('button',{name:'Prepare secure sign-in'}));
  await screen.findByRole('link',{name:'Continue to Upstox'});
  act(()=>vi.advanceTimersByTime(1001));
  expect(screen.queryByRole('link',{name:'Continue to Upstox'})).not.toBeInTheDocument();
});
