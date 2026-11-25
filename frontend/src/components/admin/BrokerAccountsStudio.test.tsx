import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import { CentralConnections } from './CentralConnections';
import { ConfirmProvider } from '../kite/ConfirmDialog';
import type { User } from '../kite/SterlingUsersPanel';

const api = vi.hoisted(() => ({get:vi.fn(),post:vi.fn(),patch:vi.fn(),put:vi.fn(),delete:vi.fn()}));
vi.mock('../../utils/api',()=>({api}));
const users = [
  {id:'default',username:'Administrator',active:true,role:'admin'},
  {id:'owner',username:'My Sterling User',active:true,role:'user'},
  {id:'other',username:'Second User',active:true,role:'user'},
] as User[];
const first = {id:'kite-one',user_id:'owner',label:'My Kite',kite_user_id:'AA0595',connected:true,is_active:true,
  has_credentials:true,updated_at_ms:12,api_key_hint:'****3',is_paper:false};
const second = {id:'kite-two',user_id:'other',label:'Other Kite',kite_user_id:'VWR597',connected:false,is_active:true,
  has_credentials:true,updated_at_ms:14,api_key_hint:'****4',is_paper:false};
const data={brokers:[first,second],preferred_login_by_user:{owner:{user_id:'owner',account_id:null,revision:0},
  other:{user_id:'other',account_id:'kite-two',revision:2}}};

beforeEach(()=>{
  vi.resetAllMocks();
  api.get.mockImplementation(async(url:string)=>url==='/api/v1/admin/brokers' ? data :
    url.endsWith('/login-credentials') ? {password_saved:false} : Promise.reject(Error(url)));
});
afterEach(cleanup);
function show(){render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}>
  <ConfirmProvider><CentralConnections users={users}/></ConfirmProvider>
</QueryClientProvider>);}

it('presents a searchable multi-user broker inventory without admin broker ownership',async()=>{
  show();
  expect(await screen.findByRole('heading',{name:'Broker Accounts Studio'})).toBeVisible();
  await screen.findByRole('article',{name:'Broker connection My Kite'});
  expect(screen.getByRole('group',{name:'Broker connection summary'})).toHaveTextContent('2');
  const picker=screen.getByRole('group',{name:'Filter broker connections'});
  fireEvent.change(within(picker).getByRole('searchbox',{name:'Search connections'}),{target:{value:'AA0595'}});
  expect(screen.getByRole('article',{name:'Broker connection My Kite'})).toBeVisible();
  expect(screen.queryByRole('article',{name:'Broker connection Other Kite'})).toBeNull();
  fireEvent.change(within(picker).getByRole('searchbox',{name:'Search connections'}),{target:{value:''}});
  fireEvent.change(within(picker).getByRole('combobox',{name:'SterlingHQ user'}),{target:{value:'other'}});
  expect(screen.getByRole('article',{name:'Broker connection Other Kite'})).toBeVisible();
  expect(screen.queryByRole('article',{name:'Broker connection My Kite'})).toBeNull();
  const createForm=screen.getByRole('heading',{name:'Add a broker connection'}).closest('form') as HTMLElement;
  expect(within(createForm).queryByRole('button',{name:'Administrator'})).toBeNull();
});

it('admin can prefer an existing user-owned connection without switching live routing',async()=>{
  api.post.mockResolvedValue({user_id:'owner',account_id:'kite-one',revision:1});
  show();
  const card=await screen.findByRole('article',{name:'Broker connection My Kite'});
  expect(within(card).getByText('Active execution selection')).toBeVisible();
  fireEvent.click(within(card).getByRole('button',{name:'Make preferred'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith(
    '/api/v1/admin/brokers/kite-one/preferred-login',{
      expected_user_id:'owner',expected_updated_at_ms:12,expected_revision:0,
    }));
  expect(api.patch).not.toHaveBeenCalled();
  expect(api.delete).not.toHaveBeenCalled();
});

it('already preferred profile disables redundant changes and never leaks credential secrets',async()=>{
  show();
  const card=await screen.findByRole('article',{name:'Broker connection Other Kite'});
  expect(within(card).getByRole('button',{name:'Preferred'})).toBeDisabled();
  expect(within(card).getByText('Preferred sign-in')).toBeVisible();
  expect(within(card).getByText('Sign-in required')).toBeVisible();
  expect(card).not.toHaveTextContent('api-secret');
  expect(api.post).not.toHaveBeenCalled();
});

it('creates a user-owned broker profile and then sets preferred login without broker execution calls',async()=>{
  api.post.mockImplementation(async(url:string)=>url==='/api/v1/admin/brokers' ?
    {...first,id:'created-broker',connected:false,updated_at_ms:222}: {user_id:'owner',account_id:'created-broker',revision:1});
  show();
  const form=screen.getByRole('heading',{name:'Add a broker connection'}).closest('form') as HTMLElement;
  fireEvent.click(within(form).getByRole('button',{name:'My Sterling User'}));
  fireEvent.change(within(form).getByRole('textbox',{name:'Connection label'}),{target:{value:'New broker'}});
  fireEvent.change(within(form).getByRole('textbox',{name:'API key'}),{target:{value:'synthetic-key'}});
  fireEvent.change(within(form).getByLabelText('API secret'),{target:{value:'synthetic-api-secret'}});
  fireEvent.click(within(form).getByRole('checkbox',{name:/Make this the user’s preferred sign-in/}));
  fireEvent.click(within(form).getByRole('button',{name:'Save broker connection'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/admin/brokers',{
    user_id:'owner',label:'New broker',api_key:'synthetic-key',api_secret:'synthetic-api-secret',
  }));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/admin/brokers/created-broker/preferred-login',{
    expected_user_id:'owner',expected_updated_at_ms:222,expected_revision:0,
  }));
  expect(await screen.findByText(/Connection created and preferred sign-in selected/)).toBeVisible();
  expect(api.patch).not.toHaveBeenCalled();
  expect(api.put).not.toHaveBeenCalled();
});

it('reports partial success when account creation succeeds but preference saving is rejected',async()=>{
  api.post.mockImplementation(async(url:string)=>{
    if(url==='/api/v1/admin/brokers')return {...first,id:'created-broker',updated_at_ms:222};
    throw new Error('Revision stale');
  });
  show();
  const form=screen.getByRole('heading',{name:'Add a broker connection'}).closest('form') as HTMLElement;
  fireEvent.click(within(form).getByRole('button',{name:'My Sterling User'}));
  fireEvent.change(within(form).getByRole('textbox',{name:'Connection label'}),{target:{value:'New broker'}});
  fireEvent.change(within(form).getByRole('textbox',{name:'API key'}),{target:{value:'synthetic-key'}});
  fireEvent.change(within(form).getByLabelText('API secret'),{target:{value:'synthetic-api-secret'}});
  fireEvent.click(within(form).getByRole('checkbox',{name:/Make this the user’s preferred sign-in/}));
  fireEvent.click(within(form).getByRole('button',{name:'Save broker connection'}));
  expect(await screen.findByText(/preferred sign-in was NOT set/)).toBeVisible();
  expect(api.post).toHaveBeenCalledTimes(2);
});
