import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SterlingUsersPanel } from '../SterlingUsersPanel';
const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() }));
vi.mock('../../../utils/api', () => ({ api }));
vi.mock('../../../store/useViewStore', () => ({ useIsSimulation: () => false }));
function show() { return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}><SterlingUsersPanel /></QueryClientProvider>); }
beforeEach(() => {
  vi.clearAllMocks();
  api.get.mockResolvedValue({ current_user_id: 'primary', users: [
    { id: 'primary', username: 'Sterling', primary: true, role: 'admin', active: true, password_set: true },
    { id: 'member', username: 'Member', primary: false, role: 'user', active: true, password_set: true },
  ] });
});
describe('Sterling users', () => {
  it('lists password status and protects the primary login', async () => {
    show(); await screen.findByText('Sterling');
    expect(screen.getByText('Admin')).toBeInTheDocument();
    expect(screen.getByText('You')).toBeInTheDocument();
    expect(screen.queryByText(/one-way hashes/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Manage Member' }));
    expect(screen.getAllByRole('button', { name: 'Suspend login' })).toHaveLength(1);
    expect(api.post).not.toHaveBeenCalled();
  });
  it('requires matching passwords before adding a user', async () => {
    show(); fireEvent.click(await screen.findByRole('button', { name: /Add user/ }));
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'new-user' } });
    fireEvent.change(screen.getByLabelText('Password', { exact: true }), { target: { value: 'Synthetic-password-123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save user' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Passwords do not match');
    expect(api.post).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('Repeat password'), { target: { value: 'Synthetic-password-123' } });
    api.post.mockResolvedValue({ id: 'new' });
    fireEvent.click(screen.getByRole('button', { name: 'Save user' }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/api/v1/auth/users', { username: 'new-user', password: 'Synthetic-password-123', role: 'user', active: true, features:{kite:false,radio:false,tv:false},visibility:{kite:true,radio:true,tv:true},configuration:{brokers:{visible:false,grants:[]},telegram:{visible:false,grants:[]},integrations:{visible:false,grants:[]},releases:{visible:false,grants:[]}} }));
  });
});

it('sets initial workspace and settings access in the creation request',async()=>{
  show();fireEvent.click(await screen.findByRole('button',{name:/Add user/}));
  fireEvent.change(screen.getByLabelText('Username'),{target:{value:'configured-user'}});
  for(const name of ['Password','Repeat password'])fireEvent.change(screen.getByLabelText(name,{exact:true}),{target:{value:'Synthetic-password-123'}});
  fireEvent.click(screen.getByLabelText('Allow radio access'));
  fireEvent.click(screen.getByLabelText('Broker settings'));
  fireEvent.click(screen.getByLabelText('Add connections'));
  api.post.mockResolvedValue({id:'configured'});
  fireEvent.click(screen.getByRole('button',{name:'Save user'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/auth/users',expect.objectContaining({features:{kite:false,radio:true,tv:false},configuration:expect.objectContaining({brokers:{visible:true,grants:[{action:'create',resource_id:'own',expires_at_ms:null}]}})})));
});

it('shows independent MFA status and requires the administrator OTP for reset', async () => {
  api.get.mockResolvedValue({current_user_id:'primary',users:[
    {id:'primary',username:'Sterling',primary:true,role:'admin',active:true,password_set:true,mfa:{enrolled:true,enrollment_pending:false,last_verified_ms:1760000000000}},
    {id:'member',username:'Member',primary:false,role:'user',active:true,password_set:true,mfa:{enrolled:true,enrollment_pending:false,last_verified_ms:null}},
  ]});
  api.post.mockResolvedValue({reset:true});
  show();
  fireEvent.click(await screen.findByRole('button',{name:'Manage Member'}));
  expect(screen.getByText('Authenticator security')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Reset authenticator'}));
  fireEvent.change(screen.getByLabelText('Your administrator TOTP code'),{target:{value:'123456'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirm reset'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/auth/users/member/mfa/reset',{administrator_totp:'123456'}));
});

it('shows redacted per-user authenticator activity only on administrator request', async () => {
  api.get.mockImplementation((path: string) => path.endsWith('/mfa/audit')
    ? Promise.resolve({user_id:'member',events:[{actor_id:'primary',event:'reset',created_ms:1760000000000}]})
    : Promise.resolve({current_user_id:'primary',users:[
      {id:'primary',username:'Sterling',primary:true,role:'admin',active:true,password_set:true},
      {id:'member',username:'Member',primary:false,role:'user',active:true,password_set:true,mfa:{enrolled:true,enrollment_pending:false,last_verified_ms:null}},
    ]}));
  show();
  fireEvent.click(await screen.findByRole('button',{name:'Manage Member'}));
  expect(api.get).not.toHaveBeenCalledWith('/api/v1/auth/users/member/mfa/audit');
  fireEvent.click(screen.getByRole('button',{name:'View security activity'}));
  expect(await screen.findByText(/reset.*administrator/)).toBeInTheDocument();
  expect(api.get).toHaveBeenCalledWith('/api/v1/auth/users/member/mfa/audit');
});

it('keeps authenticator reset open after an invalid administrator code', async () => {
  api.get.mockResolvedValue({current_user_id:'primary',users:[
    {id:'primary',username:'Sterling',primary:true,role:'admin',active:true,password_set:true},
    {id:'member',username:'Member',primary:false,role:'user',active:true,password_set:true,mfa:{enrolled:true,enrollment_pending:false,last_verified_ms:null}},
  ]});
  api.post.mockRejectedValueOnce(new Error('Code refused'));
  show();
  fireEvent.click(await screen.findByRole('button',{name:'Manage Member'}));
  fireEvent.click(screen.getByRole('button',{name:'Reset authenticator'}));
  fireEvent.change(screen.getByLabelText('Your administrator TOTP code'),{target:{value:'111111'}});
  fireEvent.click(screen.getByRole('button',{name:'Confirm reset'}));
  await screen.findAllByText(/Code refused/);
  expect(screen.getByRole('button',{name:'Confirm reset'})).toBeInTheDocument();
  expect(screen.getByLabelText('Your administrator TOTP code')).toHaveValue('111111');
});

it('uses PUT for suspension, and DELETE only for confirmed removal', async () => {
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
  api.put.mockResolvedValue({id:'member',active:false});
  api.post.mockResolvedValue({ok:true,archived:true});
  show();
  fireEvent.click(await screen.findByRole('button',{name:'Manage Member'}));
  fireEvent.click(screen.getByRole('button',{name:'Suspend login'}));
  await waitFor(()=>expect(api.put).toHaveBeenCalledWith('/api/v1/auth/users/member',
    {username:'Member',password:'',role:'user',active:false}));
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Remove user'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/auth/users/member/archive',
    {confirm_username:'Member'}));
  expect(await screen.findByText('User removed from directory. Audit identity retained.')).toBeInTheDocument();
  confirm.mockRestore();
});

it('rejects a legacy server acknowledgement that only suspended login', async () => {
  const confirm=vi.spyOn(window,'confirm').mockReturnValue(true);
  api.post.mockResolvedValue({ok:true,message:'Login suspended.'});
  show();
  fireEvent.click(await screen.findByRole('button',{name:'Manage Member'}));
  fireEvent.click(screen.getByRole('button',{name:'Remove user'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('server only suspended this login');
  confirm.mockRestore();
});
