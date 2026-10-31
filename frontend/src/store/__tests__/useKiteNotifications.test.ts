import { beforeEach, describe, expect, it } from 'vitest';
import { notifyOrder, useKiteNotifications } from '../useKiteNotifications';

beforeEach(() => useKiteNotifications.getState().clear());

describe('KITE order notification retention', () => {
  it('bounds ordinary informational notices to four recent messages', () => {
    for (let i = 0; i < 12; i++) {
      notifyOrder({ kind: 'info', title: 'Update', message: 'Event ' + i });
    }
    expect(useKiteNotifications.getState().items).toHaveLength(4);
    expect(useKiteNotifications.getState().items[0].message).toBe('Event 11');
    expect(useKiteNotifications.getState().items[3].message).toBe('Event 8');
  });

  it('never silently evicts a broker rejection or uncertain order result', () => {
    const rejected = notifyOrder({
      kind: 'rejected', title: 'Broker rejected', message: 'Check current order state',
      orderId: 'SYNTHETIC-REJECTED',
    });
    const uncertain = notifyOrder({
      kind: 'error', title: 'Order status uncertain', message: 'Do not automatically retry',
      orderId: 'SYNTHETIC-UNKNOWN',
    });
    for (let i = 0; i < 25; i++) {
      notifyOrder({ kind: 'info', title: 'Later event', message: 'Message ' + i });
    }
    const state = useKiteNotifications.getState();
    expect(state.items.filter(item => item.kind === 'info')).toHaveLength(4);
    expect(state.items.map(item => item.id)).toContain(rejected);
    expect(state.items.map(item => item.id)).toContain(uncertain);
    expect(state.items.find(item => item.id === rejected)?.orderId).toBe('SYNTHETIC-REJECTED');
    expect(state.items.find(item => item.id === uncertain)?.orderId).toBe('SYNTHETIC-UNKNOWN');
  });

  it('removes a critical notice only on explicit dismissal or clear', () => {
    const id = notifyOrder({ kind: 'error', title: 'Uncertain', message: 'Check broker' });
    const dismiss = useKiteNotifications.getState().dismiss;
    dismiss(id);
    expect(useKiteNotifications.getState().items).toEqual([]);
    notifyOrder({ kind: 'rejected', title: 'Rejected', message: 'Review' });
    useKiteNotifications.getState().clear();
    expect(useKiteNotifications.getState().items).toEqual([]);
  });
});
