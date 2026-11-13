import { useEmaTrendConfig, useUpdateEmaTrend } from './useEmaTrend';
import { useEngineConfig, usePatchEngineConfig } from './useSterlingKiteEngine';
import { useGammaMoveConfig, useUpdateGammaMove } from './useGammaMove';
import { useSnapbackConfig, useUpdateSnapback } from './useSnapback';
import { useReleaseEngineEnabled, type EngineToggleId } from './useEngineToggles';

export type AlgoToggleId = EngineToggleId;

export interface AlgoToggle {
  id: AlgoToggleId;
  label: string;
  /** This strategy's own arming bit (automatic entry requested). */
  enabled: boolean;
  /** The strategy's engine is running. A stopped engine cannot be armed. */
  engineEnabled: boolean;
  pending: boolean;
  /**
   * Real-money strategies (SuperTrend, Gamma, Snapback): DISARM only, null when off.
   * Arming goes through Trading Config → Strategy mode, which asks first and runs the
   * readiness check (audit UI-ST-01-1). EMA Trend is paper only and toggles both ways.
   */
  toggle: (() => void) | null;
  description: string;
}

/**
 * Per-strategy automatic-entry arming for SuperTrend, Gamma Unwind and Snapback.
 * Each switch only REQUESTS entries; the shared master AUTO switch and the risk and
 * safety gates stay authoritative.
 */
export function useAlgoToggles(): AlgoToggle[] {
  const engineOn = useReleaseEngineEnabled();

  const st = useEngineConfig();
  const stSet = usePatchEngineConfig();
  const gm = useGammaMoveConfig();
  const gmSet = useUpdateGammaMove();
  const sb = useSnapbackConfig();
  const sbSet = useUpdateSnapback();
  const ema = useEmaTrendConfig();
  const emaSet = useUpdateEmaTrend();

  const stAuto = st.data ? st.data.supertrend_auto_execute !== false : false;
  const gmAuto = !!(gm.data?.config as { auto_execute?: boolean } | undefined)?.auto_execute;
  const sbAuto = sb.data?.config?.auto_execute === true;

  return [

    {
      id: 'supertrend',
      label: 'SuperTrend',
      enabled: stAuto,
      engineEnabled: engineOn.supertrend,
      pending: stSet.isPending,
      toggle: st.data && stAuto ? () => stSet.mutate({ supertrend_auto_execute: false }) : null,
      description: stAuto
        ? 'Auto entry requested for ready SuperTrend signals. Safety gates still apply.'
        : 'Off. SuperTrend signals are manual only.',
    },
    {
      id: 'gamma_move',
      label: 'Gamma Unwind',
      enabled: gmAuto,
      engineEnabled: engineOn.gamma_move,
      pending: gmSet.isPending,
      toggle: gm.data && gmAuto ? () => gmSet.mutate({ auto_execute: false }) : null,
      description: gmAuto
        ? 'Auto entry requested for ENTRY-tier rows only. Safety gates still apply.'
        : 'Off. ENTRY rows can be armed manually; watchlist rows never add exposure.',
    },
    {
      id: 'snapback',
      label: 'Snapback',
      enabled: sbAuto,
      engineEnabled: engineOn.snapback,
      pending: sbSet.isPending,
      toggle: sb.data && sbAuto ? () => sbSet.mutate({ auto_execute: false }) : null,
      description: sbAuto
        ? 'Auto entry requested for armed Snapback plans. Safety gates still apply.'
        : 'Off. Snapback plans are manual only.',
    },
    { id: 'ema_trend', label: 'EMA Trend · paper', enabled: !ema.isError && ema.data?.config.auto_execute === true, engineEnabled: engineOn.ema_trend, pending: emaSet.isPending,
      toggle: ema.data && !ema.isError ? () => emaSet.mutate({ expected_revision: ema.data!.revision, changes: { auto_execute: !ema.data!.config.auto_execute } }) : null,
      description: 'Requests paper entries only. Live EMA Trend execution remains disabled.' },
  ];
}

export default useAlgoToggles;
