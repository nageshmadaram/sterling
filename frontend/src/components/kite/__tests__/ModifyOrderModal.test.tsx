import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import React from 'react';
import { ModifyOrderModal } from '../ModifyOrderModal';

const mockMutate = vi.fn();
let mockAccounts: any = { active_id: 'P1', accounts: [{ id: 'P1', is_paper: true }] };
vi.mock('../../../hooks/useKite', () => ({
  useModifyKiteOrder: () => ({ mutate: mockMutate, isPending: false }),
  useKiteAccounts: () => ({ data: mockAccounts }),
}));

const order = {
  order_id: 'o1', variety: 'regular', tradingsymbol: 'INFY', exchange: 'NSE',
  quantity: 10, price: 1500, trigger_price: 0, order_type: 'LIMIT', validity: 'DAY',
};

describe('ModifyOrderModal', () => {
  beforeEach(() => {
    mockMutate.mockClear();
  });

  it('prefills quantity and price from the order', () => {
    render(<ModifyOrderModal order={order} onClose={vi.fn()} />);
    expect(screen.getByDisplayValue('10')).toBeInTheDocument();
    expect(screen.getByDisplayValue('1500')).toBeInTheDocument();
  });

  it('submits the edited quantity and price with the order id and variety', () => {
    render(<ModifyOrderModal order={order} onClose={vi.fn()} />);
    // Quantity can only be reduced (never increased) on a Kite modify, so edit downward.
    fireEvent.change(screen.getByDisplayValue('10'), { target: { value: '5' } });
    fireEvent.click(screen.getByText('Modify'));
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'o1', variety: 'regular', quantity: 5, price: 1500 }),
      expect.anything(),
    );
  });

  it('closes on cancel without submitting', () => {
    const onClose = vi.fn();
    render(<ModifyOrderModal order={order} onClose={onClose} />);
    fireEvent.click(screen.getByText('Cancel'));
    expect(onClose).toHaveBeenCalled();
    expect(mockMutate).not.toHaveBeenCalled();
  });
});

describe('ModifyOrderModal on a live account', () => {
  it('refuses to modify and points to Kite instead of sending a request the broker path rejects', () => {
    mockAccounts = { active_id: 'L1', accounts: [{ id: 'L1', is_paper: false }] };
    const order = { order_id: '1', variety: 'regular', tradingsymbol: 'NIFTY26NOV24000CE', exchange: 'NFO', quantity: 75, price: 100, order_type: 'LIMIT', validity: 'DAY' };
    render(<ModifyOrderModal order={order} onClose={vi.fn()} />);
    expect(screen.getByRole('note').textContent).toMatch(/Modify orders and GTTs in Kite/);
    expect((screen.getByText('Modify') as HTMLButtonElement).disabled).toBe(true);
    mockAccounts = { active_id: 'P1', accounts: [{ id: 'P1', is_paper: true }] };
  });
});
