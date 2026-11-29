import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const get = vi.fn(), put = vi.fn(), patch = vi.fn(), post = vi.fn();
vi.mock('../../../utils/api', () => ({ api: { get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a),
  patch: (...a: unknown[]) => patch(...a), post: (...a: unknown[]) => post(...a), delete: vi.fn() } }));

import { SystemTelegramBot, TelegramRecipients, UserTelegram } from '../CentralIntegrations';

const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
const bot = { configured: true, token_hint: 'oldXYZ', chat_id: '4242', source: 'database', env_overrides: { bot_token: false, chat_id: false }, verified: true };

beforeEach(() => { cleanup(); [get, put, patch, post].forEach(f => f.mockReset()); });

describe('system Telegram bot', () => {
  it('shows only a hint and sends a new token for test-and-save', async () => {
    get.mockResolvedValue(bot);
    put.mockResolvedValue({ ...bot, token_hint: 'newABC' });
    wrap(<SystemTelegramBot />);
    expect(await screen.findByText(/Token •••oldXYZ · chat 4242 · last test accepted/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('New bot token'), { target: { value: '123456789:secret' } });
    fireEvent.click(screen.getByRole('button', { name: 'Test and save' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith('/api/v1/kite/telegram/system', { bot_token: '123456789:secret', chat_id: undefined }));
    expect(await screen.findByText(/Token •••newABC/)).toBeInTheDocument();
    expect((screen.getByLabelText('New bot token') as HTMLInputElement).value).toBe('');
  });

  it('reports poll conflicts without claiming delivery success', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ok:false,error_code:'POLL_CONFLICT',message:'Another process is polling this bot token.'});
    wrap(<SystemTelegramBot />);
    const btn = await screen.findByRole('button',{name:'Check bot connection'});
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);
    await waitFor(()=>expect(post).toHaveBeenCalledWith('/api/v1/kite/telegram/control/check',{}));
    expect(await screen.findByRole('alert')).toHaveTextContent('POLL_CONFLICT');
    expect(put).not.toHaveBeenCalled();
  });

  it('distinguishes current poll health from a previous send test', async () => {
    get.mockResolvedValue({...bot,verified:false});
    post.mockResolvedValue({ok:true,error_code:'',message:'Bot credentials and polling verified.'});
    wrap(<SystemTelegramBot />);
    const btn = await screen.findByRole('button',{name:'Check bot connection'});
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);
    expect(await screen.findByRole('status')).toHaveTextContent('Bot connected and polling');
    expect(screen.queryByText(/last test accepted/)).toBeNull();
  });

  it('tests outbound send without claiming /menu polling works', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ok:true,error_code:'',message:'Telegram accepted the test message. Confirm it arrived on your phone.'});
    wrap(<SystemTelegramBot />);
    const btn = await screen.findByRole('button',{name:'Send test to system chat'});
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);
    await waitFor(()=>expect(post).toHaveBeenCalledWith('/api/v1/kite/telegram/system/test',{}));
    expect(await screen.findByText(/Test accepted/)).toBeInTheDocument();
    expect(screen.queryByText('Bot connected and polling')).toBeNull();
    expect(put).not.toHaveBeenCalled();
  });

  it('rejects a revoked bot token without changing credentials', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ ok: false, error_code: 'INVALID_TOKEN',
      message: 'Bot token is invalid or revoked.' });
    wrap(<SystemTelegramBot />);
    const btn = await screen.findByRole('button', { name: 'Check bot connection' });
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);
    await waitFor(() => expect(post).toHaveBeenCalledWith('/api/v1/kite/telegram/control/check', {}));
    expect(await screen.findByRole('alert')).toHaveTextContent('INVALID_TOKEN');
    expect(screen.getByRole('alert')).toHaveTextContent('invalid or revoked');
    expect(put).not.toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
  });

  it('reports failed delivery independently of polling', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ ok: false, error_code: 'SEND_FAILED',
      message: 'Telegram did not accept a test message.' });
    wrap(<SystemTelegramBot />);
    const btn = await screen.findByRole('button', { name: 'Send test to system chat' });
    await waitFor(() => expect(btn).not.toBeDisabled());
    fireEvent.click(btn);
    await waitFor(() => expect(post).toHaveBeenCalledWith('/api/v1/kite/telegram/system/test', {}));
    expect(await screen.findByRole('alert')).toHaveTextContent('SEND_FAILED');
    expect(screen.queryByText(/Bot connected and polling/)).toBeNull();
    expect(put).not.toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
  });

  it('explains instead of offering a form when backend/.env owns the token', async () => {
    get.mockResolvedValue({ ...bot, source: 'environment', env_overrides: { bot_token: true, chat_id: false } });
    wrap(<SystemTelegramBot />);
    expect(await screen.findByText(/overrides this page/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Test and save' })).toBeNull();
  });
});

describe("a user's destination", () => {
  it('replaces the token in place', async () => {
    get.mockResolvedValue({ targets: [{ id: 't1', label: 'phone', chat_id: '77', enabled: true, bot_token_set: true, bot_token_hint: 'oldXYZ' }] });
    patch.mockResolvedValue({});
    wrap(<UserTelegram userId="USR-T" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Replace token or chat' }));
    fireEvent.change(screen.getAllByLabelText('New bot token')[0], { target: { value: '123:new' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith('/api/v1/admin/users/USR-T/telegram/t1', { bot_token: '123:new', chat_id: undefined }));
  });
});

describe('Telegram recipients (admin only)', () => {
  const users = [
    { id: 'default', username: 'operator', active: true, telegram: [{ id: 'o1', label: 'Mine', chat_id: '4242', enabled: true, bot_token_set: true, reachable: true }] },
    { id: 'USR-F', username: 'family', active: true, telegram: [] },
    { id: 'USR-P', username: 'paused', active: true, telegram: [{ id: 'p1', label: 'T', chat_id: '55501234', enabled: false, bot_token_set: true, reachable: true, system_bot: true }] },
    { id: 'USR-X', username: 'gone', active: false, telegram: [] },
  ];

  it('lists each active user with their status and links a chat with no bot token', async () => {
    get.mockResolvedValue({ ...bot, bot_username: 'SterlingBot', bot_link: 'https://t.me/SterlingBot' });
    post.mockResolvedValue({ id: 'n1', label: 'Telegram', chat_id: '55509999', enabled: true, bot_token_set: true, reachable: true, system_bot: true });
    wrap(<TelegramRecipients users={users} />);
    expect(screen.getByRole('row', { name: /family — Not linked/ })).toBeInTheDocument();
    expect(screen.getByRole('row', { name: /paused 55501234 Paused/ })).toBeInTheDocument();
    expect(screen.queryByText('gone')).toBeNull();
    expect((await screen.findAllByRole('link', { name: 'https://t.me/SterlingBot' })).length).toBeGreaterThan(0);
    const family = screen.getByRole('row', { name: /family/ });
    fireEvent.click(within(family).getByRole('button', { name: 'Link' }));
    const input = screen.getByLabelText('Telegram chat ID');
    fireEvent.change(input, { target: { value: '@someone' } });
    expect(screen.getByRole('button', { name: 'Link chat' })).toBeDisabled();
    fireEvent.change(input, { target: { value: '55509999' } });
    fireEvent.click(screen.getByRole('button', { name: 'Link chat' }));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/api/v1/admin/users/USR-F/telegram', { label: 'Telegram', chat_id: '55509999' }));
  });

  it('resumes a paused chat', async () => {
    get.mockResolvedValue(bot);
    patch.mockResolvedValue({});
    wrap(<TelegramRecipients users={users} />);
    fireEvent.click(within(screen.getByRole('row', { name: /paused/ })).getByRole('button', { name: 'Resume' }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith('/api/v1/admin/users/USR-P/telegram/p1', { enabled: true }));
  });
});
