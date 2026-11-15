import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn() }));
vi.mock('../../utils/api', () => ({ api }));
vi.mock('./CentralIntegrations', () => ({ SystemTelegramBot: () => <div>Platform bot</div> }));
import { TelegramUserAccessCard } from './TelegramAccessHub';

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
  expect(screen.getByText(/Confirm private alert delivery/)).toBeVisible();
  expect(api.post).not.toHaveBeenCalled();
});

it('shows active migration without offering a silent legacy fallback',async()=>{
  api.get.mockResolvedValue({...base,users:[{...base.users[0],
    delivery:{mode:'user_bot',confirmed_ms:now-10000,activated_ms:now,revision:2}}]});
  show();
  expect(await screen.findByText(/Sterling-user bot active/)).toBeVisible();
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
  fireEvent.click(screen.getByRole('button',{name:'Open Sterling-user bot setup'}));
  expect(onOpenBotSetup).toHaveBeenCalledTimes(1);
});
