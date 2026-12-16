/**
 * Universal alert notifications: the notification centre's data.
 *
 * Alerts arrive live over the shared stream socket (`notifications:{userId}`)
 * and are also polled over REST, so a dropped socket can delay an alert but
 * never hide one. Every alert carries the four runbook fields: what happened,
 * whether new trading is blocked, affected positions, and the next safe action.
 */
import { useEffect } from 'react';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '../utils/api';
import { subscribeNotificationFrames, type NotificationFrame } from './useKiteLiveTicks';
import { notifyOrder } from '../store/useKiteNotifications';

export type AlertSeverity = 'INFO' | 'WARNING' | 'CRITICAL';

export interface AlertDelivery {
  channel: string;
  state: 'pending' | 'delivered' | 'failed' | 'skipped';
  attempts: number;
  last_error: string;
  delivered_ms: number;
}

export interface AlertItem {
  id: string;
  uid: string;
  severity: AlertSeverity;
  category: string;
  title: string;
  what_happened: string;
  trading_blocked: boolean | null;
  affected: string[];
  next_action: string;
  created_at_ms: number;
  acknowledged: boolean;
  acknowledged_at_ms?: number;
  escalations: number;
  first_delivered_ms: number;
  deliveries?: AlertDelivery[];
  held_in_memory?: boolean;
}

export interface AlertList {
  items: AlertItem[];
  unacknowledged: number;
  critical_unacknowledged: number;
}

export const ALERT_CENTRE_KEY = ['alert-centre'] as const;
const PATH = '/api/v1/auth/notifications';
const POLL_MS = 30_000;

export function blockedText(value: boolean | null): string {
  if (value === true) return 'New trading is blocked';
  if (value === false) return 'New trading is still allowed';
  return 'Whether trading is blocked is unknown — check Sterling';
}

export function affectedText(items: string[]): string {
  return items.length ? items.join(', ') : 'none identified';
}

function asAlert(frame: NotificationFrame): AlertItem | null {
  const id = typeof frame.id === 'string' ? frame.id : '';
  if (!id) return null;
  return frame as unknown as AlertItem;
}

/** Merge one live alert into the cached list (idempotent: the server may resend). */
export function mergeAlert(queryClient: QueryClient, alert: AlertItem): boolean {
  let added = false;
  queryClient.setQueryData<AlertList>(ALERT_CENTRE_KEY, (previous) => {
    const list = previous ?? { items: [], unacknowledged: 0, critical_unacknowledged: 0 };
    const existing = list.items.find((item) => item.id === alert.id);
    if (existing) {
      return { ...list, items: list.items.map((item) => (item.id === alert.id ? { ...item, ...alert, deliveries: item.deliveries } : item)) };
    }
    added = true;
    const unacked = alert.acknowledged ? 0 : 1;
    return {
      items: [alert, ...list.items].slice(0, 200),
      unacknowledged: list.unacknowledged + unacked,
      critical_unacknowledged: list.critical_unacknowledged + (alert.severity === 'CRITICAL' ? unacked : 0),
    };
  });
  return added;
}

const shownInBrowser = new Set<string>();

/** OS-level notification while the tab is hidden; foreground critical alerts stay in the centre. */
export function showBrowserNotification(alert: AlertItem): boolean {
  if (shownInBrowser.has(alert.id) || alert.acknowledged) return false;
  try {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return false;
    const hidden = typeof document !== 'undefined' && document.hidden;
    if (!hidden) return false;
    shownInBrowser.add(alert.id);
    new Notification(`${alert.severity} · ${alert.title}`, {
      body: `${alert.what_happened}\n${blockedText(alert.trading_blocked)}. Do this: ${alert.next_action}`,
      tag: alert.id,
      requireInteraction: alert.severity === 'CRITICAL',
    });
    return true;
  } catch {
    return false; // some mobile browsers only allow notifications from a service worker
  }
}

export function resetBrowserNotificationsForTests() {
  shownInBrowser.clear();
}

export function useAlertList(enabled = true) {
  return useQuery({
    queryKey: ALERT_CENTRE_KEY,
    queryFn: ({ signal }) => api.get<AlertList>(`${PATH}?limit=50`, { signal }),
    refetchInterval: POLL_MS,
    enabled,
    staleTime: 5_000,
  });
}

/** Mount once: live socket frames → cache, toast, and browser notification. */
export function useAlertStream(enabled = true) {
  const queryClient = useQueryClient();
  useEffect(() => {
    if (!enabled) return undefined;
    return subscribeNotificationFrames((frame) => {
      const alert = asAlert(frame);
      if (!alert) return;
      const added = mergeAlert(queryClient, alert);
      if (!added) return;
      // Critical alerts remain in the centre and status badge; no foreground toast.
      // Background OS delivery and server-side alert channels are unchanged.
      if (!showBrowserNotification(alert) && alert.severity === 'WARNING' && !alert.acknowledged) {
        notifyOrder({
          kind: 'info',
          title: `${alert.severity} · ${alert.title}`,
          message: alert.next_action,
        });
      }
    });
  }, [enabled, queryClient]);
}

export function useAcknowledgeAlerts() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (ids: string[] | 'all') =>
      api.post<{ acknowledged: number; unacknowledged: number; critical_unacknowledged: number }>(
        `${PATH}/ack`, ids === 'all' ? { all: true } : { ids },
      ),
    onSuccess: (result, ids) => {
      queryClient.setQueryData<AlertList>(ALERT_CENTRE_KEY, (previous) => previous && {
        items: previous.items.map((item) => (ids === 'all' || ids.includes(item.id) ? { ...item, acknowledged: true } : item)),
        unacknowledged: result.unacknowledged,
        critical_unacknowledged: result.critical_unacknowledged,
      });
      void queryClient.invalidateQueries({ queryKey: ALERT_CENTRE_KEY });
    },
  });
}
