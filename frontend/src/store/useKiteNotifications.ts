import { create } from 'zustand';

// Order-related toast notifications, styled like Kite's own order notices.
// Two sources push here: the order-placement mutation hooks (success/rejection,
// every account) and the live order-update WS bridge (fill/cancel/reject).
// Rendered by <KiteNotifications />.
export type NotifKind = 'placed' | 'open' | 'complete' | 'cancelled' | 'rejected' | 'error' | 'info';

export interface KiteNotif {
  id: string;
  kind: NotifKind;
  title: string;
  message: string;
  orderId?: string;
  /** Presentation context only; acknowledgement and retention stay unchanged. */
  context?: 'settings' | 'history';
  ts: number;
}

interface State {
  items: KiteNotif[];
  push: (n: Omit<KiteNotif, 'id' | 'ts'>) => string;
  dismiss: (id: string) => void;
  clear: () => void;
}

// Keep transient notices bounded, but NEVER evict an unacknowledged rejection
// or ambiguous broker order result. A later informational toast must not
// obscure risk that the broker may already have accepted an order.
const MAX_TRANSIENT = 4;
const requiresAcknowledgement = (kind: NotifKind) => kind === 'rejected' || kind === 'error';
function retainNotices(items: KiteNotif[]): KiteNotif[] {
  let transient = 0;
  return items.filter(item => requiresAcknowledgement(item.kind) || ++transient <= MAX_TRANSIENT);
}

export const useKiteNotifications = create<State>((set) => ({
  items: [],
  push: (n) => {
    const id = `kn_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    set((s) => ({ items: retainNotices([{ ...n, id, ts: Date.now() }, ...s.items]) }));
    return id;
  },
  dismiss: (id) => set((s) => ({ items: s.items.filter((x) => x.id !== id) })),
  clear: () => set({ items: [] }),
}));

// Non-hook accessor so mutation hooks (which run outside the React render tree)
// can push toasts without being React components.
export const notifyOrder = (n: Omit<KiteNotif, 'id' | 'ts'>): string =>
  useKiteNotifications.getState().push(n);
