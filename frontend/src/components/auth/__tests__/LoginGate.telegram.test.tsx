import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { LoginGate } from '../LoginGate';
import { getAccessToken } from '../../../utils/auth';

vi.mock('../../../utils/api', () => ({ api: { get: vi.fn(), post: vi.fn() } }));

const unauthorized = () => Object.assign(new Error('unauthorized'), { status: 401 });
function renderGate() {
  render(<QueryClientProvider client={new QueryClient()}>
    <LoginGate><div data-testid="dashboard">dashboard</div></LoginGate>
  </QueryClientProvider>);
}

beforeEach(() => {
  sessionStorage.clear(); localStorage.clear();
  vi.stubGlobal('Telegram', { WebApp: { initData: 'user=%7B%22id%22%3A456%7D&hash=abc' } });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe('LoginGate inside Telegram', () => {
  it('requires a TOTP challenge even after Telegram has verified identity', async () => {
    const { api } = await import('../../../utils/api');
    vi.mocked(api.get).mockRejectedValueOnce(unauthorized()).mockResolvedValueOnce({ id: 'asha' });
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ok:true,json:async()=>({requires_totp:true,setup_required:false,challenge_token:'telegram-ticket'})})
      .mockResolvedValueOnce({ok:true,json:async()=>({access_token:'tg-a',refresh_token:'tg-r'})});
    vi.stubGlobal('fetch', fetchMock);
    renderGate();
    expect(await screen.findByRole('form',{name:'SterlingHQ authenticator verification'})).toBeInTheDocument();
    expect(getAccessToken()).toBe('');
    const {fireEvent} = await import('@testing-library/react');
    fireEvent.change(screen.getByLabelText('6-digit authenticator code'),{target:{value:'123456'}});
    fireEvent.submit(screen.getByRole('form',{name:'SterlingHQ authenticator verification'}));
    await waitFor(() => expect(getAccessToken()).toBe('tg-a'));
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/auth/telegram'), expect.objectContaining({ method: 'POST' }));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ init_data: 'user=%7B%22id%22%3A456%7D&hash=abc' });
    expect(getAccessToken()).toBe('tg-a');
  });

  it('explains an unlinked Telegram account and falls back to the password form', async () => {
    const { api } = await import('../../../utils/api');
    vi.mocked(api.get).mockRejectedValueOnce(unauthorized());
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 403,
      json: async () => ({ detail: 'This Telegram account is not linked to a Sterling user. Ask your administrator to link Telegram chat ID 456.' }) }));
    renderGate();
    expect(await screen.findByText(/not linked to a Sterling user/)).toBeInTheDocument();
    expect(screen.getByLabelText(/username/i)).toBeInTheDocument();
  });
});
