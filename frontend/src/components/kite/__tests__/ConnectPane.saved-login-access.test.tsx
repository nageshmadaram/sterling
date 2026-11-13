import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { AccountCard } from '../ConnectPane';
import type { KiteAccount } from '../../../types/kite';

const state = vi.hoisted(() => ({
  capabilities: {} as any,
  refetch: vi.fn(),
  get: vi.fn(),
  put: vi.fn(),
}));

vi.mock('../../../hooks/useConfigurationCapabilities', async importOriginal => {
  const real = await importOriginal<typeof import('../../../hooks/useConfigurationCapabilities')>();
  return { ...real, useConfigurationCapabilities: () => state.capabilities };
});
vi.mock('../../../utils/api', () => ({
  api: { get: state.get, put: state.put, post: vi.fn(), delete: vi.fn() },
}));
vi.mock('../../../hooks/useKite', () => ({
  useKiteStatus: () => ({ data: { connected: false } }),
  useOpenKiteLogin: () => ({ opening: false, open: vi.fn(), loginUrl: null }),
  useActivateKiteAccount: () => ({ mutate: vi.fn() }),
  useDeleteKiteAccount: () => ({ mutate: vi.fn() }),
  useTestKiteAccount: () => ({ mutate: vi.fn(), isPending: false }),
  useUpdateKiteAccount: () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false }),
  useGenerateKiteSession: () => ({ mutate: vi.fn(), isPending: false }),
  useKiteLogout: () => ({ mutate: vi.fn() }),
  useRefreshKiteSession: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('../KiteAssistedLogin', () => ({
  KiteAssistedLogin: () => <div>Assisted login active</div>,
}));
vi.mock('../ConfirmDialog', () => ({
  useConfirm: () => vi.fn(),
}));
const account = {
  id: 'account-1', label: 'Kite', kite_user_id: 'AA001',
  is_active: true, connected: false, has_credentials: true,
  has_refresh_token: false,
} as KiteAccount;
const policy = (visible: boolean, update: boolean) => ({
  user_id: 'owner', revision: 1, administrator: false, active: true,
  sections: {
    brokers: { visible, grants: update ? [{ action: 'update', resource_id: 'account-1', expires_at_ms: null }] : [] },
    integrations: { visible: false, grants: [] },
    telegram: { visible: false, grants: [] },
  },
});
function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AccountCard acc={account}/></QueryClientProvider>);
  fireEvent.click(screen.getByRole('button', { name: /Manage Kite/ }));
}

beforeEach(() => {
  vi.clearAllMocks();
  state.capabilities = { isPending: false, isError: false, data: policy(false, false), refetch: state.refetch };
  allowKiteLogin(false);
});

// The administrator's single per-user switch: Kite login management.
const ACCESS_URL = '/api/v1/kite/login-management/access';
const CREDENTIALS_URL = '/api/v1/kite/accounts/account-1/login-credentials';
function allowKiteLogin(allowed: boolean) {
  state.get.mockImplementation(async (url: string) => url === ACCESS_URL
    ? { allowed, reason: allowed ? 'permitted' : 'administrator_permission_required' }
    : { username: 'AA001', password_saved: true, automatic_login_available: true });
}
afterEach(cleanup);

it('explains that the administrator must turn on Kite login instead of leaving an empty section', async () => {
  show();
  expect(screen.getByText('Saved login')).toBeInTheDocument();
  await waitFor(() => expect(state.get).toHaveBeenCalledWith(ACCESS_URL));
  expect(screen.getByRole('status', { name: 'Saved login access status' }))
    .toHaveTextContent('Ask your administrator to turn on Kite login');
  expect(screen.getByText('Use manual login instead')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Edit login' })).toBeNull();
  expect(state.get).not.toHaveBeenCalledWith(CREDENTIALS_URL);
});
it('labels permission loading without claiming denial', () => {
  state.capabilities = { isPending: true, isError: false, data: undefined, refetch: state.refetch };
  show();
  expect(screen.getByRole('status', { name: 'Saved login access status' })).toHaveTextContent('Checking your access');
  expect(screen.queryByText('administrator must enable')).toBeNull();
});
it('offers a retry when the capability request fails', () => {
  state.capabilities = { isPending: false, isError: true, data: undefined, refetch: state.refetch };
  show();
  expect(screen.getByRole('alert', { name: 'Saved login access status' }))
    .toHaveTextContent('Could not check saved login permissions');
  fireEvent.click(screen.getByRole('button', { name: 'Retry access check' }));
  expect(state.refetch).toHaveBeenCalledTimes(1);
  expect(state.get).not.toHaveBeenCalledWith(CREDENTIALS_URL);
});
it('lets the owner edit their saved login when the administrator turned on Kite login', async () => {
  allowKiteLogin(true);
  show();
  expect(screen.getByText('Saved login')).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Edit login' })).toBeInTheDocument());
  expect(state.get).toHaveBeenCalledWith(CREDENTIALS_URL);
});
it('offers no editing when Kite login is off, even with a legacy broker update grant', async () => {
  state.capabilities = { isPending: false, isError: false, data: policy(true, true), refetch: state.refetch };
  show();
  await waitFor(() => expect(state.get).toHaveBeenCalledWith(ACCESS_URL));
  expect(screen.queryByRole('button', { name: 'Edit login' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Remove' })).toBeNull();
  expect(state.put).not.toHaveBeenCalled();
});
it('lets the owner remove their own account only while Kite login is on', async () => {
  allowKiteLogin(true);
  show();
  fireEvent.click(screen.getByText('Advanced options'));
  expect(await screen.findByRole('button', { name: 'Remove' })).toBeInTheDocument();
});

it('uses one unsegmented broker surface with manual and advanced options collapsed by default', () => {
  show();
  const card = document.querySelector('.bac-card.bac-compact');
  expect(card).not.toBeNull();
  expect(card?.querySelectorAll('.bac-primary')).toHaveLength(1);
  expect(card?.querySelectorAll('.bac-section')).toHaveLength(0);
  const manual = screen.getByText('Use manual login instead').closest('details');
  const advanced = screen.getByText('Advanced options').closest('details');
  expect(manual).not.toHaveAttribute('open');
  expect(advanced).not.toHaveAttribute('open');
  expect(advanced?.contains(card?.querySelector('.bac-footer') ?? null)).toBe(true);
  expect(manual?.contains(screen.getByRole('button', { name: /Open Kite/ }))).toBe(true);
  fireEvent.click(screen.getByText('Use manual login instead'));
  expect(manual).toHaveAttribute('open');
  expect(screen.getByRole('button', { name: /Open Kite/ })).toBeInTheDocument();
  fireEvent.click(screen.getByText('Advanced options'));
  expect(advanced).toHaveAttribute('open');
  expect(screen.getByText('Recovery & redirect URL')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Check session' })).toBeInTheDocument();
});
it('keeps credential editor editable but clears typed passwords on Cancel and card collapse', async () => {
  allowKiteLogin(true);
  show();
  fireEvent.click(await screen.findByRole('button', { name: 'Edit login' }));
  const pass = screen.getByLabelText('New password (blank = keep)') as HTMLInputElement;
  const repeat = screen.getByLabelText('Repeat password') as HTMLInputElement;
  expect(pass).toHaveAttribute('type', 'password');
  fireEvent.change(pass, { target: { value: 'temporary-pass-123' } });
  fireEvent.change(repeat, { target: { value: 'temporary-pass-123' } });
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(screen.queryByText('temporary-pass-123')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Edit login' }));
  expect(screen.getByLabelText('New password (blank = keep)')).toHaveValue('');
  fireEvent.change(screen.getByLabelText('New password (blank = keep)'), { target: { value: 'other-secret' } });
  fireEvent.click(screen.getByRole('button', { name: /Manage Kite/ }));
  fireEvent.click(screen.getByRole('button', { name: /Manage Kite/ }));
  fireEvent.click(await screen.findByRole('button', { name: 'Edit login' }));
  expect(screen.getByLabelText('New password (blank = keep)')).toHaveValue('');
  expect(state.put).not.toHaveBeenCalled();
});
it('provides API-key editing only inside Advanced and only with update permission', async () => {
  allowKiteLogin(true);
  show();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Edit login' })).toBeInTheDocument());
  const advanced = screen.getByText('Advanced options').closest('details')!;
  expect(advanced).not.toHaveAttribute('open');
  fireEvent.click(screen.getByText('Advanced options'));
  fireEvent.click(screen.getByText('API keys'));
  expect(screen.getByRole('button', { name: 'Edit API keys' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Edit API keys' }));
  expect(screen.getByRole('button', { name: 'Save changes' })).toBeInTheDocument();
  expect(screen.getByLabelText(/New API secret/)).toHaveAttribute('type','password');
});

it('requires administrator Kite login permission before enabling active-account switch', async () => {
  state.capabilities={isPending:false,isError:false,data:policy(true,true),refetch:state.refetch};
  state.get.mockImplementation(async(url:string)=>
    url==='/api/v1/kite/login-management/access'
      ? {allowed:false,reason:'administrator_permission_required'}
      : {username:'AA001',password_saved:true,automatic_login_available:true});
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}>
    <AccountCard acc={{...account,is_active:false}}
      loginPreference={{account_id:null,revision:0}}/>
  </QueryClientProvider>);
  fireEvent.click(screen.getByRole('button',{name:/Manage Kite/}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledWith('/api/v1/kite/login-management/access'));
  fireEvent.click(screen.getByText('Advanced options'));
  expect(screen.getByRole('button',{name:'Set as active'})).toBeDisabled();
  expect(await screen.findByText(/administrator must approve Kite login management/)).toBeVisible();
  expect(state.put).not.toHaveBeenCalled();
});

it('enables the switch control when the current user has an explicit login grant', async () => {
  state.capabilities={isPending:false,isError:false,data:policy(true,true),refetch:state.refetch};
  state.get.mockImplementation(async(url:string)=>
    url==='/api/v1/kite/login-management/access'
      ? {allowed:true,reason:'permitted'}
      : {username:'AA001',password_saved:true,automatic_login_available:true});
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}>
    <AccountCard acc={{...account,is_active:false}}
      loginPreference={{account_id:null,revision:0}}/>
  </QueryClientProvider>);
  fireEvent.click(screen.getByRole('button',{name:/Manage Kite/}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledWith('/api/v1/kite/login-management/access'));
  fireEvent.click(screen.getByText('Advanced options'));
  await waitFor(()=>expect(screen.getByRole('button',{name:'Set as active'})).toBeEnabled());
  expect(state.put).not.toHaveBeenCalled();
});


it('fails closed and offers a retry when Kite login grant cannot be verified', async () => {
  state.capabilities={isPending:false,isError:false,data:policy(true,true),refetch:state.refetch};
  state.get.mockImplementation(async(url:string)=>{
    if(url==='/api/v1/kite/login-management/access')throw new Error('Permission service unavailable');
    return {username:'AA001',password_saved:true,automatic_login_available:true};
  });
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}>
    <AccountCard acc={{...account,is_active:false}}
      loginPreference={{account_id:null,revision:0}}/>
  </QueryClientProvider>);
  fireEvent.click(screen.getByRole('button',{name:/Manage Kite/}));
  fireEvent.click(screen.getByText('Advanced options'));
  const error=await screen.findByRole('alert');
  expect(error).toHaveTextContent('Could not verify your Kite login permission');
  expect(screen.getByRole('button',{name:'Set as active'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Retry login access check'})).toBeEnabled();
  expect(state.put).not.toHaveBeenCalled();
});
