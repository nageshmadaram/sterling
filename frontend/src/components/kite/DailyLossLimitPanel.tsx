import React from 'react';
import {
  BORDER, Field, MUTED, Section, TEXT, inputStyle,
} from './kiteSettingsPrimitives';
import { ConfigNote, PanelCard, SettingsDraftBar } from './config/ConfigPrimitives';
import { useUnsavedDraftGuard } from './config/unsavedDraftGuard';
import {
  useClearDailyLossLimit, useDailyLossLimit, useSetDailyLossLimit,
} from '../../hooks/useDailyLossLimit';

/**
 * The account's daily-loss breaker.
 *
 * One pair of thresholds used to serve the whole process, nothing in the app
 * ever set them, and no screen showed them — so every account halted at the
 * shipped ₹1,500 whatever its size, and the first anyone knew of it was an
 * order coming back 423.
 *
 * Both numbers are entered as a positive rupee amount and stored negative. A
 * loss is what the field is for, and asking someone to type a minus sign in
 * front of a limit is how you end up with a limit of +1500 that can never
 * trigger.
 */
const inr = (n: number) => `₹${Math.abs(n).toLocaleString('en-IN')}`;

export function DailyLossLimitPanel() {
  const { data, isLoading } = useDailyLossLimit();
  const save = useSetDailyLossLimit();
  const clear = useClearDailyLossLimit();

  // A draft, so a half-typed number never round-trips to the breaker.
  const [draft, setDraft] = React.useState<{ warn: string; halt: string } | null>(null);
  React.useEffect(() => { setDraft(null); }, [data?.soft_warn_inr, data?.hard_halt_inr]);
  const draftDirty = !!data && draft != null
    && (Number(draft.warn) !== Math.abs(data.soft_warn_inr) || Number(draft.halt) !== Math.abs(data.hard_halt_inr));
  useUnsavedDraftGuard('daily-loss', draftDirty);

  if (isLoading || !data) {
    return <PanelCard><div style={{ color: MUTED, fontSize: 11.5, padding: '10px 0' }}>Loading…</div></PanelCard>;
  }

  const warn = draft ? draft.warn : String(Math.abs(data.soft_warn_inr));
  const halt = draft ? draft.halt : String(Math.abs(data.hard_halt_inr));
  const warnNum = Number(warn);
  const haltNum = Number(halt);
  // The administrator sets the most this user may lose in a day; the user may only be stricter.
  const adminLimit = data.administrator_limit;
  const adminMax = adminLimit && adminLimit.enabled ? Math.abs(adminLimit.hard_halt_inr) : null;
  const withinAdmin = adminMax == null || haltNum <= adminMax;
  const valid = Number.isFinite(warnNum) && Number.isFinite(haltNum)
    && warnNum > 0 && haltNum > 0 && haltNum >= warnNum && withinAdmin;
  const dirty = draft != null
    && (warnNum !== Math.abs(data.soft_warn_inr) || haltNum !== Math.abs(data.hard_halt_inr));

  const levelColour = data.level === 'halt' ? 'var(--k-red)'
    : data.level === 'warning' ? 'var(--k-orange)' : MUTED;

  const apply = () => {
    save.mutate({
      enabled: true,
      soft_warn_inr: -Math.abs(warnNum),
      hard_halt_inr: -Math.abs(haltNum),
    });
  };

  return (
    <PanelCard>
      <Section
        title="Daily loss limit"
        description="Stops new trades for the day after losing the halt amount."
        summary={data.enabled ? `Halt at ${inr(data.hard_halt_inr)}` : 'Off'}
        defaultOpen
        persistKey="daily-loss"
      >
        <Field
          label="Administrator's limit"
          hint="The most your administrator allows you to lose in a day. You can set a stricter limit below."
        >
          <span data-testid="daily-loss-admin-limit" style={{ color: TEXT, fontSize: 'var(--sdl-type-footnote-size)', fontWeight: 600 }}>
            {adminLimit && !adminLimit.enabled
              ? 'Off for today, by your administrator'
              : adminMax != null ? `Halt at ${inr(adminMax)}` : `Halt at ${inr(data.default.hard_halt_inr)}`}
          </span>
        </Field>

        <Field label="Warn at" hint="Colours the readout. Places no order and blocks nothing.">
          <input
            type="number" min={1} step={100} value={warn} style={inputStyle}
            data-testid="daily-loss-warn"
            onChange={(e) => setDraft({ warn: e.target.value, halt })}
          />
        </Field>

        <Field
          label="Halt at"
          hint="Losing this much stops all new trades for the rest of the day."
        >
          <input
            type="number" min={1} step={100} value={halt} style={inputStyle}
            data-testid="daily-loss-halt"
            onChange={(e) => setDraft({ warn, halt: e.target.value })}
          />
        </Field>

        {!valid && withinAdmin && (
          <ConfigNote>
            Both figures are a loss, so both must be above zero, and the halt cannot be
            smaller than the warning — otherwise it would halt before it ever warned.
          </ConfigNote>
        )}
        {!withinAdmin && adminMax != null && (
          <ConfigNote>
            Your administrator allows at most {inr(adminMax)} a day. Choose that or less, or ask
            your administrator to change their limit.
          </ConfigNote>
        )}
        {data.halted_today && (
          <ConfigNote>
            The daily loss limit was reached today. New trades stay blocked until tomorrow unless
            your administrator resumes today. Exits are never blocked.
          </ConfigNote>
        )}

        <div style={{
          display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap',
          padding: '10px 0', borderTop: `1px solid ${BORDER}`, marginTop: 4,
        }}>

          {(data.own_limit ?? data.is_account_override) && (
            <button
              type="button" onClick={() => clear.mutate()} disabled={clear.isPending}
              style={{
                padding: '6px 14px', fontSize: 11.5, fontWeight: 600, fontFamily: 'inherit',
                borderRadius: 6, border: `1px solid ${BORDER}`, background: 'transparent',
                color: MUTED, cursor: 'pointer',
              }}
            >
              Use the administrator's limit
            </button>
          )}
          <span style={{ color: MUTED, fontSize: 10.5, marginLeft: 'auto' }}>
            {data.own_limit
              ? 'You set a stricter limit for yourself.'
              : adminLimit && !adminLimit.is_default
                ? "On your administrator's limit."
                : `On the shared default, ${inr(data.default.hard_halt_inr)}.`}
          </span>
        </div>

        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, padding: '2px 0' }}>
          <span style={{ color: MUTED, fontSize: 10.5 }}>Realised today</span>
          <span style={{ color: data.pnl_inr < 0 ? levelColour : TEXT, fontSize: 12, fontWeight: 700 }}>
            {data.pnl_inr < 0 ? `−${inr(data.pnl_inr)}` : inr(data.pnl_inr)}
          </span>
          {data.enabled && data.level !== 'clear' && (
            <span style={{ color: levelColour, fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase' }}>
              {data.level === 'halt' ? 'Halted' : 'Warning'}
            </span>
          )}
        </div>
        <SettingsDraftBar dirty={dirty} saving={save.isPending} applyDisabled={!valid}
          applyTitle={valid ? undefined : withinAdmin ? 'Halt must be at least the warning, and both above zero' : "Halt cannot exceed your administrator's limit"}
          onApply={() => apply()} onDiscard={() => setDraft(null)} />
      </Section>
    </PanelCard>
  );
}
