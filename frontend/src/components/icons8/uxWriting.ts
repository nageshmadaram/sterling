/**
 * Sterling UX Writing Guide & Transformer
 * Rewrites button labels, empty state headlines, and error messages
 * so users always know precisely what happens next.
 */

export interface ActionDescriptor {
  label: string;
  hint?: string;
  role?: 'primary' | 'secondary' | 'danger' | 'ghost';
}

export interface ErrorDescriptor {
  title: string;
  explanation: string;
  actionText: string;
  secondaryActionText?: string;
}

export const UX_COPY = {
  // ── Authentication & Broker Sessions ──
  BROKER_CONNECT: {
    label: 'Connect broker account',
    hint: 'Opens Zerodha Kite secure authentication',
    role: 'primary',
  },
  BROKER_RECONNECT: {
    label: 'Reconnect live broker stream',
    hint: 'Refreshes session token & order channels',
    role: 'primary',
  },
  BROKER_DISCONNECT: {
    label: 'Disconnect broker session',
    hint: 'Safely halts automated order placement',
    role: 'danger',
  },
  SESSION_EXPIRED: {
    title: 'Broker session expired',
    explanation: 'Your Kite session expired at market close or after 24 hours. Reconnect to resume live data and order execution.',
    actionText: 'Reconnect Kite account',
    secondaryActionText: 'Continue in simulation mode',
  },

  // ── Orders & Trading Actions ──
  ORDER_BUY: (qty: number, symbol: string): ActionDescriptor => ({
    label: `Buy ${qty} ${symbol}`,
    hint: 'Places limit order with stop-loss protection',
    role: 'primary',
  }),
  ORDER_SELL: (qty: number, symbol: string): ActionDescriptor => ({
    label: `Sell ${qty} ${symbol}`,
    hint: 'Places limit sell or exit order',
    role: 'danger',
  }),
  ORDER_CANCEL_ALL: {
    label: 'Cancel all open orders',
    hint: 'Removes pending orders from exchange book',
    role: 'danger',
  },
  POSITION_SQUARE_OFF: {
    label: 'Square off all open positions',
    hint: 'Instantly executes market exits to lock P&L',
    role: 'danger',
  },

  // ── Workspace Navigation ──
  SWITCH_WORKSPACE: (target: string): ActionDescriptor => ({
    label: `Switch to ${target}`,
    hint: 'Transitions your active canvas and docks',
    role: 'primary',
  }),
  REQUEST_ACCESS: (feature: string): ActionDescriptor => ({
    label: `Request ${feature} workspace access`,
    hint: 'Notifies your administrator for account approval',
    role: 'primary',
  }),

  // ── Error Resolutions ──
  NETWORK_OFFLINE: {
    title: 'Connection interrupted',
    explanation: 'Market data feed disconnected. Sterling will automatically retry every 5 seconds.',
    actionText: 'Retry connection now',
    secondaryActionText: 'Check network status',
  },
  ORDER_REJECTED: (reason: string): ErrorDescriptor => ({
    title: 'Order rejected by exchange',
    explanation: reason || 'Insufficient margin or strike price out of execution bounds.',
    actionText: 'Modify order parameters',
    secondaryActionText: 'View account margin',
  }),
  DATA_FEED_STALE: {
    title: 'Tick stream delayed',
    explanation: 'Feed timestamp lags by more than 3 seconds. Execution throttled for safety.',
    actionText: 'Resynchronize tick feed',
  },

  // ── Dialog & Form Dismissals ──
  DISMISS: {
    label: 'Dismiss & keep active',
    role: 'ghost',
  },
  SAVE_PROFILE: {
    label: 'Save profile & appearance',
    role: 'primary',
  },
};

/**
 * Format any vague status string into clear actionable copy
 */
export function formatActionCopy(vagueText: string, context?: string): string {
  const lower = vagueText.trim().toLowerCase();
  switch (lower) {
    case 'submit':
      return context ? `Submit ${context}` : 'Submit and confirm';
    case 'retry':
      return context ? `Retry ${context}` : 'Try connection again';
    case 'save':
      return 'Save changes & apply';
    case 'close':
    case 'cancel':
      return 'Dismiss';
    case 'ok':
      return 'Understood';
    case 'loading':
    case 'loading…':
      return context ? `Loading ${context}…` : 'Synthesizing live stream…';
    default:
      return vagueText;
  }
}
