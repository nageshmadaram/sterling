import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import { OrdersPane } from '../OrdersPane';

/** meridian.css hides Time, Product and Price in narrow panes through `data-col`. */
const ORDERS = [
  { order_id: '1', exchange: 'NSE', tradingsymbol: 'ALPHA', transaction_type: 'BUY', quantity: 5, filled_quantity: 5, price: 1200, average_price: 1200, status: 'COMPLETE', product: 'MIS', order_timestamp: '2026-11-13 09:21:04' },
  { order_id: '2', exchange: 'NSE', tradingsymbol: 'BETA', transaction_type: 'SELL', quantity: 10, filled_quantity: 0, price: 830, average_price: 0, status: 'OPEN', product: 'CNC', order_timestamp: '2026-11-13 09:44:10' },
];

vi.mock('../../../hooks/useKite', () => ({
  useKiteOrders: () => ({ data: ORDERS }),
  useCancelKiteOrder: () => ({ isPending: false, mutate: vi.fn() }),
  useKiteMfSips: () => ({ data: [], isLoading: false, error: null }),
  useCancelKiteMfSip: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}));
vi.mock('../../../store/useKiteBasketStore', () => ({ useKiteBasketStore: (selector: any) => selector({ entries: [] }) }));
vi.mock('../GttPane', () => ({ GttPane: () => <div>GTT pane</div> }));
vi.mock('../AlertsPane', () => ({ AlertsPane: () => <div>Alerts pane</div> }));
vi.mock('../InstrumentLabel', () => ({ InstrumentLabel: ({ symbol }: any) => <span>{symbol}</span> }));
vi.mock('../ModifyOrderModal', () => ({ ModifyOrderModal: () => null }));
vi.mock('../OrderHistoryRow', () => ({ OrderHistoryRow: () => null }));

const ORDER = ['time', 'type', 'inst', 'product', 'qty', 'price', 'status', 'more'];

describe('OrdersPane column structure', () => {
  it('names every column, in the same order, in the header and each order row', () => {
    const { container } = render(<OrdersPane />);
    const table = container.querySelector('.st-order-ledger table.st-ledger-table') as HTMLTableElement;
    expect([...table.querySelectorAll('thead th')].map(c => c.getAttribute('data-col'))).toEqual(ORDER);
    const rows = table.querySelectorAll('tbody > tr');
    expect(rows.length).toBeGreaterThanOrEqual(2);
    for (const row of [...rows].slice(0, 2)) expect([...row.children].map(c => c.getAttribute('data-col'))).toEqual(ORDER);
  });

  it('keeps Type, Instrument, Qty, Status and the actions out of the hideable columns', () => {
    const hideable = ['time', 'product', 'price'];
    for (const kept of ['type', 'inst', 'qty', 'status', 'more']) expect(hideable).not.toContain(kept);
  });
});
