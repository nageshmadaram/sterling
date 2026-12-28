import {StudioDisclosure} from '../../studio/StudioDisclosure';
import {ArcReadState} from '../../studio/arc/ArcReadState';
import {useEditionStore} from '../../studio/editionStore';
import { StrategyModeInfo } from './board/StrategyModeInfo';
import React from 'react';
import {
  useEngineConfig, useResetEngineConfig, useRunScan, useSetEngineConfig,
} from '../../hooks/useSterlingKiteEngine';
import {
  BORDER, ChoiceRow, DIM, Field, MUTED, ORANGE, Section, SOFT, Switch, TEXT,
} from './kiteSettingsPrimitives';
import { ConfigNote, PanelCard, SettingsDraftBar } from './config/ConfigPrimitives';
import { useUnsavedDraftGuard } from './config/unsavedDraftGuard';
import { EnginePowerHeader } from './config/EnginePowerHeader';
import { ContractsGroup, ExpirySettingsGroup, InstrumentsGroup, SignalSourceGroup } from './config/ScanSettings';
import { OptionContractsPicker } from './config/OptionContractsPicker';
import {
  EXIT_MODE_OPTIONS, FIELDS, TRAIL_OPTIONS, exitModeLabel, scanSourceLabel,
} from './config/registry';
import type { EngineConfigModel } from '../../types/kiteEngine';
import { notifyOrder } from '../../store/useKiteNotifications';

/**
 * SuperTrend engine settings — shared order with Navigator:
 * draft bar → power → chart → instruments → contracts → expiry → engine-specific.
 */
export function SuperTrendEnginePanel() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const { data: serverCfg, isLoading, isError, refetch, isFetching, error } = useEngineConfig();
  const setCfg = useSetEngineConfig();
  const resetCfg = useResetEngineConfig();
  const runScan = useRunScan();

  const [draft, setDraft] = React.useState<EngineConfigModel | null>(null);
  const [dirty, setDirty] = React.useState(false);
  const [resetConfirm, setResetConfirm] = React.useState(false);

  // Leaving this section unmounts the panel and the draft with it.
  useUnsavedDraftGuard('supertrend', dirty);

  React.useEffect(() => {
    if (!serverCfg) return;
    if (!dirty) setDraft(serverCfg);
  }, [serverCfg, dirty]);

  if(studio&&isLoading)return <ArcReadState label="SuperTrend settings" pending/>;
  if(studio&&(isError||(!serverCfg)))return <ArcReadState label="SuperTrend settings" retry={refetch} busy={isFetching} error={error}/>;
  if (isLoading || !draft) {
    return <div style={{ padding: 18, color: DIM, fontSize: 12 }}>Loading SuperTrend settings…</div>;
  }

  const cfg = draft;

  const patch = (values: Partial<EngineConfigModel>) => {
    setDraft((prev) => (prev ? { ...prev, ...values } : prev));
    setDirty(true);
    setResetConfirm(false);
  };

  const handleApply = () => {
    if (!draft) return;
    setCfg.mutate(draft, {
      onSuccess: () => {
        setDirty(false);
        notifyOrder({context:'settings', kind: 'info', title: 'Settings updated', message: 'SuperTrend settings applied.' });
        runScan.mutate();
      },
      // Without this a failed save was completely silent: the draft stayed dirty
      // and nothing anywhere said the write had not landed, so the user reads the
      // still-showing "Unsaved changes" as their own unfinished edit rather than a
      // rejected one — and walks away believing the engine took the new settings.
      onError: (err) => {
        notifyOrder({context:'settings',
          kind: 'error',
          title: 'Settings NOT saved',
          message: `SuperTrend settings were not applied: ${String(
            (err as Error)?.message ?? 'the save was rejected')}. Your changes are still here — try Apply again.`,
        });
      },
    });
  };

  const handleDiscard = () => {
    if (serverCfg) setDraft(serverCfg);
    setDirty(false);
    setResetConfirm(false);
  };

  const handleReset = () => {
    if (!resetConfirm) {
      setResetConfirm(true);
      return;
    }
    resetCfg.mutate(undefined, {
      onSuccess: () => {
        setDirty(false);
        setResetConfirm(false);
        runScan.mutate();
      },
    });
  };

  const on = cfg.engine_enabled;
  const trailLabel = TRAIL_OPTIONS.find((o) => o.value === cfg.trail_target)?.label ?? cfg.trail_target;
  const indexExpiries = cfg.scan_expiries_indices ?? cfg.scan_expiries;
  // The derivatives pass is the only one that charts a contract's own premium,
  // so this knob is meaningless unless that pass actually runs.
  const derivSourceActive = cfg.scan_source === 'derivatives' || cfg.scan_source === 'both';
  const derivMonthlyOnly = (cfg.deriv_expiries ?? ['monthly']).join() === 'monthly';
  const instrumentsSummary = !(cfg.scan_stock_contracts ?? true)
    ? `${cfg.scan_indices.length} indices · no stocks`
    : cfg.scan_all_stocks
      ? `All F&O · ${cfg.scan_indices.length} indices`
      : `${cfg.scan_stocks.length} stocks · ${cfg.scan_indices.length} indices`;

  const saving = setCfg.isPending;

  return (
    <>
      <EnginePowerHeader
        name="SuperTrend"
        tagline="Triple SuperTrend on the selected mode’s Heikin-Ashi candles."
        on={on}
        liveOn={serverCfg?.engine_enabled ?? on}
        busy={saving}
        onToggle={() => patch({ engine_enabled: !on })}
        runningNote="Scanning for signals. Open trades are managed."
        offNote="Scanning is off. Open trades keep their stops and exits."
      />

      <StudioDisclosure label="Strategy notes"><StrategyModeInfo engine="supertrend" st={cfg} /></StudioDisclosure>
      <PanelCard>
        <Section title="Trading horizon" summary={cfg.horizon_mode ?? 'swing'} description="Candle size and hold time. Close open trades before changing." defaultOpen persistKey="st-horizon">
          <Field label="Mode" hint="Intraday exits by 15:20. Overnight holds up to 3 days, never over weekends.">
            <ChoiceRow value={cfg.horizon_mode ?? 'swing'} options={[
              { value: 'ultra_scalping', label: 'Ultra scalp' }, { value: 'scalping', label: 'Scalp' },
              { value: 'intraday', label: 'Intraday' }, { value: 'overnight', label: 'Overnight' }, { value: 'swing', label: 'Swing · Default' },
            ]} onChange={value => patch({ horizon_mode: value as EngineConfigModel['horizon_mode'], signal_timeframe_minutes: null })} />
          </Field>
          {(cfg.horizon_mode ?? 'swing') === 'swing'
            ? <Field label="Original Swing candle" hint="Original mode is fixed at completed 60-minute Heikin-Ashi bars; an hourly mode is not a separate trading mode.">
                <span style={{ fontSize: 12 }}>60-minute Heikin-Ashi · fixed original</span>
              </Field>
            : <Field label="Signal timeframe" hint="Only completed candles can authorize entries.">
                <ChoiceRow value={String(cfg.signal_timeframe_minutes ?? ({ ultra_scalping: 1, scalping: 5, intraday: 15, overnight: 60, swing: 60 }[cfg.horizon_mode ?? 'intraday']))}
                  options={({ ultra_scalping: [1], scalping: [1, 3, 5], intraday: [5, 15, 30], overnight: [30, 60], swing: [60] }[cfg.horizon_mode ?? 'intraday']).map(value => ({ value: String(value), label: `${value} min` }))}
                  onChange={value => patch({ signal_timeframe_minutes: Number(value) })} />
              </Field>}
        </Section>
        <Section
          title="Chart source"
          description="Which price series SuperTrend reads a setup from."
          summary={scanSourceLabel(cfg.scan_source)}
          defaultOpen
          persistKey="st-chart">
          <SignalSourceGroup
            name="supertrend-signal-source"
            value={cfg.scan_source}
            onChange={(v) => patch({ scan_source: v })}
          />
          {derivSourceActive && (
            <Field
              label={FIELDS.deriv_expiries.label}
              hint={FIELDS.deriv_expiries.help}
            >
              <ChoiceRow
                value={derivMonthlyOnly ? 'monthly' : 'follow'}
                options={[
                  { value: 'monthly', label: 'Monthly only', hint: 'Recommended. Every contract has room to warm up.' },
                  { value: 'follow', label: 'Follow index expiries', hint: 'Includes weekly contracts; slower horizons can make their useful entry window too narrow.' },
                ]}
                onChange={(v) => patch({ deriv_expiries: v === 'monthly' ? ['monthly'] : null })}
              />
              <ConfigNote>
                Each contract needs at least 21 completed candles to warm up the indicators.
                The selected signal interval determines the elapsed time: 21 minutes at 1m,
                105 minutes at 5m, or 21 trading hours at 60m (about 3.5 sessions).
                {derivMonthlyOnly
                  ? ' This source scans monthly contracts only; the other sources retain their configured expiry choices.'
                  : ' Weekly contracts have less history before expiry and can remain silent until warmup completes.'}
              </ConfigNote>
            </Field>
          )}
        </Section>

        <Section
          title="Instruments"
          description="The indices and F&O stocks this engine watches."
          summary={instrumentsSummary}
          defaultOpen
          persistKey="st-instruments">
          <InstrumentsGroup
            idPrefix="SuperTrend"
            indices={cfg.scan_indices}
            stocks={cfg.scan_stocks}
            allStocks={cfg.scan_all_stocks}
            stockContracts={cfg.scan_stock_contracts ?? true}
            onChange={(next) => patch(next)}
          />
        </Section>

        <Section
          title="Contracts"
          description="Which strikes and expiry cycles SuperTrend resolves."
          summary={`${cfg.strike_moneyness.length} strikes · ${indexExpiries.join(' + ')}`}
          defaultOpen
          persistKey="st-contracts">
          <ContractsGroup
            strikes={cfg.strike_moneyness}
            indexExpiries={indexExpiries}
            onChange={(next) => patch(next)}
          />
          <OptionContractsPicker
            config={cfg}
            onSave={(patchData) => patch(patchData)}
            saving={saving}
          />
        </Section>

        <Section
          title="Expiry"
          description="Rules governing contract days-to-expiry and settlement dates."
          summary={`${cfg.expiry_dte_min ?? 0}–${cfg.expiry_dte_max ?? 400} DTE${cfg.avoid_expiry_day ? ' · avoid expiry day' : ''}`}
          defaultOpen
          persistKey="st-expiry">
          <ExpirySettingsGroup
            dteMin={cfg.expiry_dte_min ?? 0}
            dteMax={cfg.expiry_dte_max ?? 400}
            avoidExpiryDay={cfg.avoid_expiry_day ?? false}
            dteDefaults={{ min: 0, max: 400 }}
            dteNote={
              <>
                Separate from the expiry square-off below: this decides which
                contracts may be <em>entered</em>, that one closes a position
                already held as its contract runs out.
              </>
            }
            onChange={(next) => patch(next)}
          />
        </Section>

        <Section
          title="Direction"
          description="Which side of a SuperTrend alignment may open a trade."
          summary={(cfg.allow_short ?? false) ? 'Long and short' : 'Long only'}
          persistKey="st-direction">
          <Field label={FIELDS.allow_short.label} hint={FIELDS.allow_short.help}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
              <Switch
                checked={cfg.allow_short ?? false}
                label="Take short entries on a bear alignment"
                onChange={() => patch({ allow_short: !(cfg.allow_short ?? false) })}
              />
              <span style={{ color: TEXT, fontSize: 11.5 }}>
                {(cfg.allow_short ?? false) ? 'Both directions' : 'Long only'}
              </span>
            </div>
          </Field>
          <ConfigNote>
            Tested on 7.5 years of index data: shorts made about nothing. Long-only makes a bit more with less drawdown.
          </ConfigNote>
        </Section>

        <Section
          title="Trail tightness"
          description="Which line the stop follows once a trade is running."
          summary={`${trailLabel}${cfg.exit_aligned_trail ? ' · anchored to exit counter' : ''}`}
          defaultOpen
          persistKey="st-trail">
          <Field label={FIELDS.trail_target.label} hint={FIELDS.trail_target.help}>
            <ChoiceRow
              value={cfg.trail_target} options={TRAIL_OPTIONS}
              onChange={(v) => patch({ trail_target: v })}
            />
          </Field>
          <Field label={FIELDS.exit_aligned_trail.label} hint={FIELDS.exit_aligned_trail.help}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
              <Switch
                checked={cfg.exit_aligned_trail ?? false} label="Anchor stop to exit counter"
                onChange={() => patch({ exit_aligned_trail: !(cfg.exit_aligned_trail ?? false) })}
              />
              <span style={{ color: TEXT, fontSize: 11.5 }}>
                {cfg.exit_aligned_trail ? 'Aligned to exit counter' : 'Tightest fast line'}
              </span>
            </div>
          </Field>
        </Section>

        <Section
          title="Exit rule"
          description="What closes a SuperTrend trade."
          summary={`${exitModeLabel(cfg.exit_mode)}${(cfg.price_stop_exit ?? true) ? ' · trail enforced' : ' · counter only'}`}
          defaultOpen
          persistKey="st-exit">
          <Field label={FIELDS.exit_mode.label} hint={FIELDS.exit_mode.help}>
            <ChoiceRow
              value={cfg.exit_mode} options={EXIT_MODE_OPTIONS}
              onChange={(v) => patch({ exit_mode: v })}
            />
          </Field>
          <Field label={FIELDS.price_stop_exit.label} hint={FIELDS.price_stop_exit.help}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
              <Switch
                checked={cfg.price_stop_exit ?? true} label="Enforce the trailing stop as a real exit"
                onChange={() => patch({ price_stop_exit: !(cfg.price_stop_exit ?? true) })}
              />
              <span style={{ color: TEXT, fontSize: 11.5 }}>
                {(cfg.price_stop_exit ?? true) ? 'Trail or exit counter, whichever fires first' : 'Exit counter only'}
              </span>
            </div>
          </Field>
          <ConfigNote>
            Entry is fixed: all three SuperTrend lines must be green and the signal fresh on the
            latest completed candle of the selected mode. Filters that can refuse an automatic entry live under{' '}
            <b>Automatic rules</b>. A position already held by the server-side tick monitor has its
            trail enforced regardless of the board exit rule.
          </ConfigNote>
        </Section>
      </PanelCard>

      <SettingsDraftBar
        dirty={dirty}
        saving={saving}
        onApply={handleApply}
        onDiscard={handleDiscard}
        onReset={handleReset}
        resetConfirm={resetConfirm}
      />

      <style>{`
        @media (max-width: 640px) {
          .sk-config-summary { display: none; }
          .sk-config-section-body { padding: 0 14px 18px !important; }
          .sk-config-field { grid-template-columns: 1fr !important; gap: 8px !important; }
          .sk-config-check-grid { grid-template-columns: 1fr !important; }
        }
      `}</style>
    </>
  );
}

export default SuperTrendEnginePanel;
