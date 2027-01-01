import { cleanup, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { StudioStatus, StudioStatusBadge } from './StudioStatus';

vi.mock('../../hooks/useAlertCentre', () => ({
  useAlertList: () => ({ data: { unacknowledged: 12, critical_unacknowledged: 1, items: [] } }),
}));

afterEach(cleanup);

it('renders unread notification badge count on the dock Status icon', () => {
  const qc = new QueryClient();
  render(
    <QueryClientProvider client={qc}>
      <StudioStatusBadge />
    </QueryClientProvider>,
  );
  expect(screen.getByTestId('studio-status-badge')).toHaveTextContent('12');
  expect(screen.getByTestId('studio-status-badge')).toHaveAttribute('data-critical', 'true');
});

it('keeps portal targets mounted when collapsed on mobile and exposes bottom bar customize settings', () => {
  const prevWidth = window.innerWidth;
  Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: 390 });
  try {
    render(<StudioStatus open={false} onOpenChange={() => {}} />);
    expect(document.getElementById('studio-pulse-slot')).not.toBeNull();
    expect(document.getElementById('studio-status-actions')).not.toBeNull();
    expect(document.getElementById('studio-status-tray')).toHaveAttribute('data-open', 'false');
    expect(screen.getByRole('button', { name: 'Bottom bar settings' })).toBeInTheDocument();
  } finally {
    Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: prevWidth });
  }
});
