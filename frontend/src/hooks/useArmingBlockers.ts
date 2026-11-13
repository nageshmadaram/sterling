import { useConfirm } from '../components/kite/ConfirmDialog';
import { notifyOrder } from '../store/useKiteNotifications';
import { useIsSimulation } from '../store/useViewStore';
import type { ReadinessResponse } from '../types/kiteEngine';
import {
  recoveryLabel,
  recoveryNeedsAttention,
  safeModeEngaged,
  useLiveStatus,
  type LiveStatus,
} from './useLiveStatus';
import { useEngineConfig, useEngineReadiness, usePatchEngineConfig } from './useSterlingKiteEngine';

/**
 * Everything that stops new entries, in one list: the backend readiness blockers plus
 * what the live-status feed reports. Arming automatic entry is refused while any exist.
 * Shared by every control that can arm ALGO so they cannot drift apart (audit UI-ST-01-2).
 */
export function armingBlockers(readiness: ReadinessResponse | null | undefined, live: LiveStatus | null): string[] {
  const blockers: string[] = [...(readiness?.blockers ?? [])];
  if (safeModeEngaged(live) === true) {
    const why = live?.safeMode.reason ? ` (${live.safeMode.reason})` : '';
    blockers.push(`Safe mode is ON${why}. New entries are blocked until trading is resumed.`);
  }
  if (live?.liveExecution === false) {
    blockers.push(live?.killSwitch === false
      ? 'Live trading is off. No new trades.'
      : 'Kill switch is on. No new trades.');
  }
  if (recoveryNeedsAttention(live)) {
    blockers.push(`Recovery: ${recoveryLabel(live?.recoveryState)}. Resolve it before new entries.`);
  }
  return blockers;
}

export function useArmingBlockers() {
  const { data: readiness, refetch } = useEngineReadiness();
  const { data: liveResult } = useLiveStatus();
  const live = liveResult?.available ? liveResult.status : null;
  return { readiness, live, refetch, blockers: armingBlockers(readiness, live) };
}

/**
 * Turn the shared master `auto_execute` ON the guarded way: re-check readiness, refuse
 * with the reasons when anything blocks, otherwise ask a confirm that names whose money
 * is at risk. Only then write the flag. The server re-checks and stays authoritative.
 */
export function useArmMasterAuto() {
  const confirm = useConfirm();
  const sim = useIsSimulation();
  const setCfg = usePatchEngineConfig();
  const { data: cfg } = useEngineConfig();
  const { refetch, live } = useArmingBlockers();

  const arm = async (): Promise<boolean> => {
    let current;
    try {
      current = await refetch();
    } catch {
      notifyOrder({ kind: 'error', title: 'Readiness unavailable', message: 'Automatic entry remains off.' });
      return false;
    }
    const blockers = armingBlockers(current.data, live);
    if (current.isError || current.data?.ready_for_live !== true || blockers.length > 0) {
      notifyOrder({
        kind: 'error',
        title: 'Automatic entry stays off',
        message: blockers.length > 0
          ? `Fix these first: ${blockers.join(' ')}`
          : 'Readiness could not be confirmed. Automatic entry remains off.',
      });
      return false;
    }
    const risk = cfg?.risk_pct != null ? `up to ${cfg.risk_pct}% of F&O capital per trade` : 'the configured risk per trade';
    const cap = cfg?.max_daily_loss_pct != null ? `, and stops new entries after a ${cfg.max_daily_loss_pct}% daily loss` : '';
    const ok = await confirm(sim
      ? {
        title: 'Arm automatic entry · PRACTICE (virtual money)',
        body: `Ready signals will place orders on the virtual account by themselves. No real orders are sent. Each trade risks ${risk}${cap}.`,
        confirmLabel: 'Arm practice ALGO',
      }
      : {
        title: 'Arm automatic entry · LIVE (real money)',
        body: `Ready signals will place REAL orders on your Zerodha account by themselves. Each trade risks ${risk} of real money${cap}. Losses are real. Safety checks still apply.`,
        confirmLabel: 'Arm ALGO with real money',
        danger: true,
      });
    if (!ok) return false;
    try {
      await setCfg.mutateAsync({ auto_execute: true });
    } catch (err) {
      notifyOrder({ kind: 'error', title: 'Automatic entry stays off', message: (err as Error).message });
      return false;
    }
    notifyOrder({ kind: 'info', title: 'Automatic entry changed', message: 'Automatic entry armed. Safety gates still apply.' });
    return true;
  };

  return { arm, busy: setCfg.isPending };
}
