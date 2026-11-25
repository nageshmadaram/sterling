import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, cleanup, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn() }));
vi.mock('../../utils/api', () => ({ api }));
vi.mock('./CentralIntegrations', () => ({ SystemTelegramBot: () => <div>Platform bot</div> }));
import { TelegramAccessHub, TelegramUserAccessCard } from './TelegramAccessHub';

const now = Date.now();
const base = {
  users: [{ user_id:'owner', username:'My Sterling User', active:true,
    binding:{status:'approved', telegram_id:'2222222222', features:['alerts'], verified:true,
      requested_ms:now-60000, approved_ms:now-50000, revision:3, expires_ms:null},
    delivery:{mode:'legacy',confirmed_ms:now-10000,activated_ms:null,revision:1} }],
  features:[]
};
function show(onOpenBotSetup?: () => void) {
  const q=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={q}><TelegramUserAccessCard userId="owner" onOpenBotSetup={onOpenBotSetup} /></QueryClientProvider>);
  return q;
}
beforeEach(() => { vi.resetAllMocks(); api.get.mockResolvedValue(base); });
afterEach(() => cleanup());

it('requires prior private confirmation and uses both expected revisions',async()=>{
  api.post.mockResolvedValue({delivery:{mode:'user_bot',activated_ms:now,revision:2}});
  show();
  const activate=await screen.findByRole('button',{name:'Activate user-bot alerts'});
  expect(activate).toBeEnabled();
  fireEvent.click(activate);
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith(
    '/api/v1/admin/telegram-user/users/owner/alerts/cutover',
    {expected_binding_revision:3,expected_route_revision:1}));
  expect(api.put).not.toHaveBeenCalled();
});

it('does not allow cutover without a Telegram two-way receipt',async()=>{
  api.get.mockResolvedValue({...base, users:[{...base.users[0],
    delivery:{mode:'legacy',confirmed_ms:null,activated_ms:null,revision:0}}]});
  show();
  const activate=await screen.findByRole('button',{name:'Activate user-bot alerts'});
  expect(activate).toBeDisabled();
  expect(screen.getByText(/Confirm alert delivery/)).toBeVisible();
  expect(api.post).not.toHaveBeenCalled();
});

it('shows active migration without offering a silent legacy fallback',async()=>{
  api.get.mockResolvedValue({...base,users:[{...base.users[0],
    delivery:{mode:'user_bot',confirmed_ms:now-10000,activated_ms:now,revision:2}}]});
  show();
  expect(await screen.findByText(/SterlingHQ-user bot active/)).toBeVisible();
  expect(screen.getByText(/not selected/)).toBeVisible();
  expect(screen.queryByRole('button',{name:'Activate user-bot alerts'})).toBeNull();
});

it('blocks cutover while a legacy send holds a durable lease',async()=>{
  api.get.mockResolvedValue({...base, users:[{...base.users[0],
    delivery:{mode:'legacy',confirmed_ms:now-10000,activated_ms:null,revision:1,
      in_flight_legacy:2}}]});
  show();
  const activate=await screen.findByRole('button',{name:'Activate user-bot alerts'});
  expect(activate).toBeDisabled();
  expect(screen.getByText(/2 legacy send\(s\) still in flight/)).toBeVisible();
  expect(api.post).not.toHaveBeenCalled();
});

it('routes the administrator to user-bot setup when enrollment is blocked',async()=>{
  const onOpenBotSetup=vi.fn();
  api.get.mockImplementation((path: string)=>Promise.resolve(path.endsWith('/settings')
    ? {configured:false,token_set:false,username:'',bot_link:'',source:'unconfigured',worker_state:'unconfigured'}
    : {...base,users:[{...base.users[0],binding:{status:'unlinked',telegram_id:'',features:[],verified:false,revision:0,expires_ms:null}}]}));
  show(onOpenBotSetup);
  expect(await screen.findByText(/Enrollment blocked: an administrator must connect/)).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Open SterlingHQ-user bot setup'}));
  expect(onOpenBotSetup).toHaveBeenCalledTimes(1);
});

it('offers an explicit read-only dashboard preset without saving it automatically',async()=>{
  api.get.mockResolvedValue({...base,users:[{...base.users[0],
    binding:{status:'verified',telegram_id:'1234567890',features:[],verified:true,
      requested_ms:now,approved_ms:null,revision:2,expires_ms:null}}]});
  api.put.mockResolvedValue({binding:{status:'approved'}});
  show();
  fireEvent.click(await screen.findByRole('button',{name:'Select standard read-only dashboard access'}));
  expect(screen.getByRole('checkbox',{name:/Kite funds, positions & orders/})).toBeChecked();
  expect(screen.getByRole('checkbox',{name:/SterlingHQ signals/})).toBeChecked();
  expect(screen.getByRole('checkbox',{name:/Kite connection/})).toBeChecked();
  expect(api.put).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Approve Telegram access'}));
  await waitFor(()=>expect(api.put).toHaveBeenCalledWith(
    '/api/v1/admin/telegram-user/users/owner/approval',
    {alerts:false,account_health:true,mfa_help:false,broker_read:true,
     signals_read:true,expires_ms:null,expected_revision:2}));
});

it('identifies a verified member requesting the standard dashboard without granting access',async()=>{
  api.get.mockResolvedValue({...base,users:[{...base.users[0],
    dashboard_requested_ms:1800000000000,
    binding:{status:'verified',telegram_id:'1234567890',features:[],verified:true,
      requested_ms:now,approved_ms:null,revision:2,expires_ms:null}}]});
  show();
  expect(await screen.findByText(/This SterlingHQ user requested Kite and signals dashboard access/)).toBeVisible();
  expect(screen.getByRole('button',{name:'Select standard read-only dashboard access'})).toBeVisible();
  expect(api.put).not.toHaveBeenCalled();
});

it('surfaces approved alert-only members in dashboard request review filter',async()=>{
  api.get.mockResolvedValue({...base,users:[{...base.users[0],
    dashboard_requested_ms:1800000000000}]});
  const q = new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={q}><TelegramAccessHub /></QueryClientProvider>);
  fireEvent.click(screen.getByRole('button',{name:/User access/}));
  fireEvent.change(screen.getByRole('combobox',{name:'Access state'}),{target:{value:'requests'}});
  expect(await screen.findByText(/This SterlingHQ user requested Kite and signals dashboard access/)).toBeVisible();
  expect(screen.getByRole('button',{name:'Select standard read-only dashboard access'})).toBeVisible();
  expect(api.put).not.toHaveBeenCalled();
});


it.each(['preset', 'checkbox', 'expiry'])('blocks stale %s permission edits after a background refresh', async (edit) => {
  const q = show();
  const preset = await screen.findByRole('button', {name:'Select standard read-only dashboard access'});
  if (edit === 'preset') fireEvent.click(preset);
  if (edit === 'checkbox') fireEvent.click(screen.getByRole('checkbox', {name:/SterlingHQ signals/}));
  if (edit === 'expiry') fireEvent.change(screen.getByLabelText('Permission expiration (optional)'),
    {target:{value:'2099-01-01T12:00'}});
  await act(async () => {q.setQueryData(['admin-user-telegram'], {...base, users:[{...base.users[0],
    binding:{...base.users[0].binding, revision:4, features:['account_health']}}]});});
  expect(await screen.findByRole('alert')).toHaveTextContent('Telegram access changed while you were editing');
  const save = screen.getByRole('button', {name:'Save feature permissions'});
  expect(save).toBeDisabled();
  fireEvent.click(save);
  expect(api.put).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', {name:'Discard stale permission edits'}));
  expect(save).toBeEnabled();
  expect(screen.getByRole('checkbox', {name:/SterlingHQ signals/})).not.toBeChecked();
  expect(screen.getByRole('checkbox', {name:/Kite connection/})).toBeChecked();
  fireEvent.click(save);
  await waitFor(() => expect(api.put).toHaveBeenCalledWith(
    '/api/v1/admin/telegram-user/users/owner/approval', expect.objectContaining({expected_revision:4})));
});


it('opens the review queue first and keeps bot setup separate',async()=>{
  api.get.mockResolvedValue({...base,users:[{...base.users[0],dashboard_requested_ms:Date.now()}]});
  const q=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={q}><TelegramAccessHub /></QueryClientProvider>);
  expect(await screen.findByText('1 user needs your review')).toBeVisible();
  expect(screen.getByRole('combobox',{name:'Access state'})).toHaveValue('review');
  expect(screen.queryByText('Platform bot')).toBeNull();
  expect(api.put).not.toHaveBeenCalled();expect(api.post).not.toHaveBeenCalled();
});
