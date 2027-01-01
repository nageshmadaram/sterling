import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { StudioNavigationDialog } from './StudioNavigationDialog';

afterEach(cleanup);

it('visually separates ARC navigation groups with unlabeled dividers and skips empty groups', () => {
  const mk = (id: string, label: string) => ({ id, label, icon: null, active: id === 'dashboard', onOpen: vi.fn() });
  const { container } = render(
    <StudioNavigationDialog
      open
      onClose={vi.fn()}
      items={[
        mk('dashboard', 'Overview'),
        mk('signals', 'Signals'),
        mk('orders', 'Orders'),
        mk('positions', 'Positions'),
        mk('connect', 'Settings'),
      ]}
    />,
  );
  // Group 0 (dashboard, signals) | sep | Group 1 (orders, positions) | sep | Group 3 (connect) — skipped empty group 2!
  const seps = container.ownerDocument.querySelectorAll('.su-nav-sep');
  expect(seps).toHaveLength(2);
  expect(screen.getByRole('button', { name: 'Overview' })).toHaveAttribute('aria-current', 'page');
});
