import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { PositionsPane } from '../PositionsPane';

const mockMutateAsync = vi.fn();
const mockNotifyOrder = vi.fn();

vi.mock('../../../store/useKiteNotifications', () => ({
  notifyOrder: (...args: any[]) => mockNotifyOrder(...args),
}));

const NET = [
  { exchange: 'NFO', tradingsymbol: 'NIFTY26NOV23000CE', product: 'NRML', quantity: 65, average_price: 100, last_price: 101, pnl: 65, multiplier: 1, instrument_token: 1 },
  { exchange: 'NFO', tradingsymbol: 'NIFTY26NOV23100CE', product: 'NRML', quantity: 65, average_price: 90, last_price: 91, pnl: 65, multiplier: 1, instrument_token: 2 },
  { exchange: 'NFO', tradingsymbol: 'NIFTY26NOV23200CE', product: 'NRML', quantity: 65, average_price: 80, last_price: 81, pnl: 65, multiplier: 1, instrument_token: 3 },
];

vi.mock('../../../hooks/useKite', () => ({
  useConvertKitePosition: () => ({ isPending: false, isError: false, isSuccess: false, mutate: vi.fn() }),
  useKitePositions: () => ({ data: { net: NET }, error: null, refetch: vi.fn(), isFetching: false }),
  useKiteLtp: () => ({ data: undefined }),
  useKiteQuote: () => ({ data: undefined }),
  useKiteWatchlist: () => ({ add: vi.fn() }),
  useKiteAccounts: () => ({ data: undefined }),
  usePlaceKiteOrder: () => ({ mutateAsync: mockMutateAsync }),
}));

vi.mock('../EnginePositionsPane', () => ({ EnginePositionsPane: () => null }));

beforeEach(() => {
  mockMutateAsync.mockReset();
  mockNotifyOrder.mockReset();
  vi.spyOn(window, 'confirm').mockReturnValue(true);
});

describe('PositionsPane Exit Selected', () => {
  it('attempts every selected exit when one fails, reports it, and keeps the failed row selected', async () => {
    mockMutateAsync
      .mockResolvedValueOnce({ order_id: 'o1' })
      .mockRejectedValueOnce(new Error('RMS: margin exceeds'))
      .mockResolvedValueOnce({ order_id: 'o3' });
    const qc = new QueryClient();
    qc.setQueryData(['kite-positions'], { net: NET });
    render(<QueryClientProvider client={qc}><PositionsPane /></QueryClientProvider>);

    for (const row of NET) fireEvent.click(screen.getByLabelText(`Select ${row.tradingsymbol} NRML`));
    fireEvent.click(screen.getByText('Exit Selected (3)'));

    await waitFor(() => expect(mockMutateAsync).toHaveBeenCalledTimes(3));
    await waitFor(() => expect(mockNotifyOrder).toHaveBeenCalledWith(expect.objectContaining({
      kind: 'error', title: '1 of 3 exits failed', message: expect.stringContaining('NIFTY26NOV23100CE: RMS: margin exceeds'),
    })));
    await waitFor(() => expect(screen.getByText('Exit Selected (1)')).toBeInTheDocument());
  });
});
