import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup, fireEvent, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const api = vi.hoisted(() => ({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../utils/api', () => ({ api }));
import { MyTelegramCard } from '../MyTelegramCard';

const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MyTelegramCard /></QueryClientProvider>);
const empty = {binding:{status:'unlinked',telegram_id:'',features:[],verified:false},bot:{configured:true,username:'SterlingUserBot',bot_link:'https://t.me/SterlingUserBot'}};
afterEach(()=>{cleanup();vi.useRealTimers();});
beforeEach(()=>{cleanup();vi.resetAllMocks();api.get.mockResolvedValue(empty);});

describe('Sterling user Telegram enrollment',()=>{
  it('requests an identity-verified bot link, never the admin bot',async()=>{
    api.post.mockResolvedValue({status:'pending',bot_link:'https://t.me/SterlingUserBot?start=private',expires_in_seconds:900});
    show();
    fireEvent.click(await screen.findByText('Advanced: connect using a numeric Telegram ID'));
    const field = screen.getByRole('textbox',{name:'Your numeric Telegram user ID'});
    fireEvent.change(field,{target:{value:'1234567890'}});
    fireEvent.click(screen.getByRole('button',{name:'Request Telegram access'}));
    await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/telegram-user/enrollment',{telegram_id:'1234567890'}));
    expect(await screen.findByRole('link',{name:'Open secure Telegram invitation'})).toHaveAttribute('href','https://t.me/SterlingUserBot?start=private');
    expect(screen.queryByText('@myalgo147bot')).toBeNull();
  });
  it('shows pending identity status without broker information',async()=>{
    api.get.mockResolvedValue({...empty,binding:{status:'verified',telegram_id:'••••7890',features:[],verified:true}});
    show();
    expect(await screen.findByText(/Waiting for your SterlingHQ administrator/)).toBeVisible();
    expect(screen.queryByText(/Kite account number/)).toBeNull();
  });
  it('shows only server-granted user features after approval',async()=>{
    api.get.mockResolvedValue({...empty,binding:{status:'approved',telegram_id:'••••7890',features:['alerts','mfa_help'],verified:true}});
    show();
    expect(await screen.findByText('Your Telegram identity is approved')).toBeVisible();
    expect(screen.getByText('Telegram alerts')).toBeVisible();
    expect(screen.getByText('Authenticator recovery guidance')).toBeVisible();
    expect(screen.queryByText('Linked Kite account summary')).toBeNull();
  });
  it('explains who configures an unavailable user bot and blocks enrollment',async()=>{
    api.get.mockResolvedValue({...empty,bot:{configured:false,username:'',bot_link:''}});
    show();
    expect(await screen.findByText(/Telegram enrollment is not available yet/)).toBeVisible();
    expect(screen.getByText(/Administration → Telegram → Bot connections/)).toBeVisible();
    expect(screen.queryByRole('button',{name:'Request Telegram access'})).toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  });
  it('offers one-tap binding without asking for a numeric Telegram ID',async()=>{
    api.post.mockResolvedValue({status:'pending',bot_link:'https://t.me/SterlingUserBot?start=private-one-tap',expires_in_seconds:900});
    show();
    fireEvent.click(await screen.findByRole('button',{name:'Connect with Telegram'}));
    await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/telegram-user/enrollment/quick',{}));
    expect(await screen.findByRole('link',{name:'Open secure Telegram invitation'}))
      .toHaveAttribute('href','https://t.me/SterlingUserBot?start=private-one-tap');
    expect(screen.getByText(/No numeric Telegram ID is needed for one-tap connections/)).toBeVisible();
  });
  it('lets an already-approved alerts user request read-only dashboard access without re-enrollment',async()=>{
    api.get.mockResolvedValue({...empty, binding:{status:'approved',telegram_id:'••••7890',features:['alerts'],verified:true},
      dashboard_request:{status:'not_requested',requested_ms:null}});
    api.post.mockResolvedValue({status:'pending',requested_ms:1800000000000});
    show();
    fireEvent.click(await screen.findByRole('button',{name:'Request my dashboard access'}));
    await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/telegram-user/dashboard-request',{}));
    expect(await screen.findByText(/Dashboard access requested/)).toBeVisible();
    expect(screen.getByText('Telegram alerts')).toBeVisible();
  });
  it('shows automatic one-tap dashboard request pending and never grants client-side',async()=>{
    api.get.mockResolvedValue({...empty,binding:{status:'verified',telegram_id:'••••7890',features:[],verified:true},
      dashboard_request:{status:'pending',requested_ms:1800000000000}});
    show();
    expect(await screen.findByText(/Dashboard access requested/)).toBeVisible();
    expect(screen.queryByRole('button',{name:'Request my dashboard access'})).toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  });
  it('does not accept a Telegram group ID as enrollment input',async()=>{
    show();
    fireEvent.click(await screen.findByText('Advanced: connect using a numeric Telegram ID'));
    const field=screen.getByRole('textbox',{name:'Your numeric Telegram user ID'});
    fireEvent.change(field,{target:{value:'-1001234567890'}});
    expect(screen.getByRole('button',{name:'Request Telegram access'})).toBeDisabled();
    expect(api.post).not.toHaveBeenCalled();
  });
});


it('reuses a valid invitation and blocks duplicate requests during cooldown',async()=>{
  api.post.mockResolvedValue({status:'pending',bot_link:'https://t.me/SterlingUserBot?start=test',expires_in_seconds:900});
  show();fireEvent.click(await screen.findByRole('button',{name:'Connect with Telegram'}));
  expect(await screen.findByRole('link',{name:'Open secure Telegram invitation'})).toBeVisible();
  expect(screen.queryByRole('button',{name:'Connect with Telegram'})).toBeNull();
  expect(screen.getByRole('button',{name:/New link available in/})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Request Telegram access'})).toBeDisabled();
  expect(api.post).toHaveBeenCalledTimes(1);
});

it('removes expired invitations and allows a fresh connection',async()=>{
  api.post.mockResolvedValue({status:'pending',bot_link:'https://t.me/SterlingUserBot?start=test',expires_in_seconds:1});
  show();fireEvent.click(await screen.findByRole('button',{name:'Connect with Telegram'}));
  await screen.findByRole('link',{name:'Open secure Telegram invitation'});
  expect(await screen.findByText(/Your invitation expired/,{},{timeout:2500})).toBeVisible();
  expect(screen.queryByRole('link',{name:'Open secure Telegram invitation'})).toBeNull();
  expect(screen.getByRole('button',{name:'Connect with Telegram'})).toBeDisabled(); // 60s replacement limit remains in force.
});

it.each(['verified','revoked'])('removes invitation on server-confirmed %s state',async(status)=>{
  api.post.mockResolvedValue({status:'pending',bot_link:'https://t.me/SterlingUserBot?start=test',expires_in_seconds:900});
  const q=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={q}><MyTelegramCard /></QueryClientProvider>);
  fireEvent.click(await screen.findByRole('button',{name:'Connect with Telegram'}));
  await screen.findByRole('link',{name:'Open secure Telegram invitation'});
  const updated={...empty,binding:{...empty.binding,status,verified:status==='verified'}};
  api.get.mockResolvedValue(updated);
  await act(async()=>{await q.cancelQueries({queryKey:['telegram-user-me']});q.setQueryData(['telegram-user-me'],updated);});
  await waitFor(()=>expect(screen.queryByRole('link',{name:'Open secure Telegram invitation'})).toBeNull());
  expect(api.post).toHaveBeenCalledTimes(1);
});
