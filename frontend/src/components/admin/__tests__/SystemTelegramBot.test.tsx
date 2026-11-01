import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const get = vi.fn(), put = vi.fn(), patch = vi.fn(), post = vi.fn();
vi.mock('../../../utils/api', () => ({ api: { get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a),
  patch: (...a: unknown[]) => patch(...a), post: (...a: unknown[]) => post(...a), delete: vi.fn() } }));

import { SystemTelegramBot, UserTelegram } from '../CentralIntegrations';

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

  it('reports a competing poller even when an old test succeeded', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ ok: false, error_code: 'POLL_CONFLICT',
      message: 'Another process is polling this bot token.' });
    wrap(<SystemTelegramBot />);
    expect(await screen.findByText(/last test accepted/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Check bot connection' }));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/api/v1/kite/telegram/control/check', {}));
    expect(await screen.findByRole('alert')).toHaveTextContent('POLL_CONFLICT');
    expect(screen.getByRole('alert')).toHaveTextContent('Another process is polling');
  });

  it('reports live polling separately from a stored verification flag', async () => {
    get.mockResolvedValue({ ...bot, verified: false });
    post.mockResolvedValue({ ok: true, error_code: '', message: 'Bot credentials and live polling verified.' });
    wrap(<SystemTelegramBot />);
    fireEvent.click(await screen.findByRole('button', { name: 'Check bot connection' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Bot connected and polling');
    expect(screen.queryByText(/last test accepted/)).toBeNull();
  });

  it('does not expose tokens or mutate the bot when checking for a revoked token', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ ok: false, error_code: 'INVALID_TOKEN',
      message: 'Bot token is invalid or revoked.' });
    wrap(<SystemTelegramBot />);
    fireEvent.click(await screen.findByRole('button', { name: 'Check bot connection' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('INVALID_TOKEN');
    expect(put).not.toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
    expect(screen.queryByText('123456789:SECRET_TOKEN')).toBeNull();
  });

  it('separately tests outgoing messages without claiming /menu polling is healthy', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ ok: true, error_code: '',
      message: 'Telegram accepted the test message. Confirm it arrived on your phone.' });
    wrap(<SystemTelegramBot />);
    fireEvent.click(await screen.findByRole('button', { name: 'Send test to system chat' }));
    await waitFor(() => expect(post).toHaveBeenCalledWith('/api/v1/kite/telegram/system/test', {}));
    expect(await screen.findByText(/Test accepted/)).toBeInTheDocument();
    expect(screen.queryByText(/Bot connected and polling/)).toBeNull();
    expect(put).not.toHaveBeenCalled();
  });

  it('reports failed delivery separately from the polling status', async () => {
    get.mockResolvedValue(bot);
    post.mockResolvedValue({ ok: false, error_code: 'SEND_FAILED',
      message: 'Telegram did not accept a test message.' });
    wrap(<SystemTelegramBot />);
    fireEvent.click(await screen.findByRole('button', { name: 'Send test to system chat' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('SEND_FAILED');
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
