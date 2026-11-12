import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const get = vi.fn();
vi.mock('../../../utils/api', () => ({ api: { get: (...a: unknown[]) => get(...a) } }));

import { MyTelegramCard } from '../MyTelegramCard';

const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MyTelegramCard /></QueryClientProvider>);
const base = { linked: false, chat_id_masked: '', reachable: false, paused: false, bot_username: 'SterlingBot', bot_link: 'https://t.me/SterlingBot' };

beforeEach(() => { cleanup(); get.mockReset(); });

describe('My Telegram alerts (read-only)', () => {
  it('explains how to get linked, with no inputs', async () => {
    get.mockResolvedValue(base);
    show();
    expect(await screen.findByText('Telegram alerts are not set up for you.')).toBeInTheDocument();
    expect(screen.getByText(/Request a Sterling-user bot invitation/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '@SterlingBot' })).toBeNull();
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('shows the masked chat and who manages it', async () => {
    get.mockResolvedValue({ ...base, linked: true, chat_id_masked: '••••1234', reachable: true });
    show();
    expect(await screen.findByText('••••1234')).toBeInTheDocument();
    expect(screen.getByText(/Managed by your administrator/)).toBeInTheDocument();
  });

  it('says when the administrator paused alerts', async () => {
    get.mockResolvedValue({ ...base, linked: true, chat_id_masked: '••••1234', paused: true });
    show();
    expect(await screen.findByText(/they are paused/)).toBeInTheDocument();
  });
});
