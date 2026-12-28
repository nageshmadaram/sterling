/**
 * The chrome above every signal board.
 *
 * Replaces two problems at once.
 *
 * The engine picker was three flat text tabs that said only a name — nothing
 * about whether an engine was even running, or whether it had anything for you.
 * Now each tab carries a live state dot and its armed count, so the choice of
 * where to look is informed before you look.
 *
 * The control strip was a single row mixing three unrelated kinds of control:
 * server-side engine config (SOURCE, EXIT), local view filters (VIEW, Best,
 * Ended), and actions (rescan, settings). Worse, SOURCE and EXIT are SuperTrend
 * rules that were sitting above Navigator rows they could not affect. Controls
 * now declare their `scope`, and a control whose engine is not on screen is not
 * rendered — a live setting next to rows it does not govern is a lie about what
 * changing it will do.
 *
 * The layout is a fixed grammar so muscle memory survives switching engines:
 *
 *   [ engine tabs ........................ ] [ rescan ] [ settings ]
 *   [ search ................. ] [ filters ] [ engine-specific controls ]
 */
import React from 'react';
import {useEditionStore} from '../../../studio/editionStore';
import { k, tint } from '../../../styles/kiteUI';
import { ENGINE_LABEL, type EngineId } from './boardTypes';
import { Tip } from '../InfoTooltip';
import { useStellarTheme } from '../../stellar/useStellarTheme';

export interface EngineTabState {
  id: EngineId;
  /**
   * Server-side on/off, for the state dot and the tab's own copy.
   *
   * No longer decides whether the tab EXISTS: a switched-off engine is filtered
   * out upstream, because the operator who stopped it does not need a tab
   * explaining that they stopped it. This still distinguishes "on but quiet"
   * from "armed and holding" for the engines that are shown.
   */
  running: boolean;
  /** Active display rows, including view-only modes; not executable entries. */
  live: number;
  /** Records loaded into this board; not instruments processed by a scan. */
  loadedRecords: number;
}

export function StateDot({ running, live }: { running: boolean; live: number }) {
  const tone = !running ? k.dim : live > 0 ? k.green : k.amber;
  return (
    <span
      aria-hidden
      title={!running ? 'Engine disabled' : live > 0 ? `${live} active rows` : 'Engine enabled; no active rows'}
      style={{
        width: 6, height: 6, borderRadius: '50%', background: tone, flexShrink: 0,
        // Only a live, armed engine pulses. Motion is reserved for the one
        // state that wants attention, or it stops meaning anything.
        animation: running && live > 0 ? 'sb-pulse 1.8s ease-in-out infinite' : undefined,
      }}
    />
  );
}

export function EngineTabs({ tabs, active, onSelect, afterSupertrend, trailingTab }: {
  tabs: readonly EngineTabState[];
  active: string;
  onSelect: (id: EngineId) => void;
  afterSupertrend?: React.ReactNode;
  trailingTab?: React.ReactNode;
}) {
  const stellar = useStellarTheme();
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const tabsRef=React.useRef<HTMLDivElement>(null);
  React.useLayoutEffect(()=>{
    if(!studio)return;
    const list=tabsRef.current,selected=list?.querySelector<HTMLElement>('[aria-selected="true"]');
    if(list&&selected){const left=selected.offsetLeft-list.offsetLeft;list.scrollLeft=Math.max(0,left-(list.clientWidth-selected.offsetWidth)/2);}
  },[active,studio]);
  return (
    <div ref={tabsRef} role="tablist" aria-label="Signal engine" style={{ display: 'flex', flex: 1, minWidth: 0 }}>
      {tabs.map((tab) => {
        const on = tab.id === active;
        return (
          <React.Fragment key={tab.id}>
            <button
              role="tab"
              aria-selected={on}
              aria-label={`${ENGINE_LABEL[tab.id]}, ${tab.running ? 'enabled' : 'disabled'}, ${tab.live} active rows, ${tab.loadedRecords} loaded records`}
              title="Loaded records may include prior scans and view-only modes; not scan coverage or execution eligibility."
              onClick={() => onSelect(tab.id)}
              className="sb-tab"
              style={{
                flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 5,
                padding: '7px 6px', border: 0,
                borderBottom: `2px solid ${on ? 'var(--k-brand)' : 'transparent'}`,
                background: 'transparent',
                color: on ? k.text : k.dim,
                fontSize: 9.5, fontWeight: on ? 700 : 500, letterSpacing: stellar ? 'normal' : '.05em',
                fontFamily: 'inherit', cursor: 'pointer', whiteSpace: 'nowrap',
              }}
            >
              <StateDot running={tab.running} live={tab.live} />
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{stellar ? ENGINE_LABEL[tab.id] : ENGINE_LABEL[tab.id].toUpperCase()}</span>
              {tab.running && tab.live > 0 && (
                <span className="su-engine-tab-count" style={{
                  fontSize: 8.5, fontWeight: 700, color: k.green, background: tint(k.green, 14),
                  border: `1px solid ${tint(k.green, 35)}`, borderRadius: 8, padding: '0 4px', minWidth: 14, textAlign: 'center',
                }}>
                  {tab.live}
                </span>
              )}
            </button>
            {tab.id === 'supertrend' ? afterSupertrend : null}
          </React.Fragment>
        );
      })}
      {trailingTab}
    </div>
  );
}

export function ToolbarButton({ title, onClick, active, disabled, children }: {
  title: string;
  onClick: () => void;
  active?: boolean;
  disabled?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      aria-pressed={active}
      onClick={onClick}
      disabled={disabled}
      className="sb-tool"
      style={{
        width: 24, height: 24, display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
        border: 0, borderRadius: 0,
        background: 'transparent',
        color: active ? 'var(--k-blue-kite-fill)' : k.dim,
        cursor: disabled ? 'default' : 'pointer', opacity: disabled ? 0.45 : 1, padding: 0,
      }}
    >
      {children}
    </button>
  );
}

/*
 * `ToolbarControl` lived here. It rendered a control's name as coloured text
 * OUTSIDE the control, while COLUMNS and BEST LEG carried their names inside
 * their own chips — two conventions on one row.
 *
 * The name moved inside the chip (see `InlineDropdown`'s `label`), which left
 * this as a bare tooltip wrapper around an interactive element — and that was
 * actively worse: hovering the chip to click it painted the tooltip over the
 * menu it had just opened. The explanation is now the chip's own `title`, which
 * cannot overlap anything, and this component is gone rather than left dead.
 */

/**
 * Separates server-side settings from local view filters.
 *
 * Left of it changes what is scanned or how trades exit, for everyone. Right of
 * it changes only what this browser shows. That distinction is worth a visible
 * line — it is the difference between filtering a list and changing a live
 * trading rule.
 */
export function ScopeDivider() {
  return (
    <Tip text="Scope — left of this line, settings are saved on the server and change what is scanned and how live trades exit. Right of it, filters change only what this browser shows.">
      <span
        tabIndex={0}
        aria-label="Scope divider between engine settings and local view filters"
        style={{ width: 1, alignSelf: 'stretch', minHeight: 14, background: k.border, flexShrink: 0, margin: '0 4px', outlineOffset: 3 }}
      />
    </Tip>
  );
}

export function EngineToolbar({ children }: { children: React.ReactNode }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 6, padding: '5px 10px',
      borderBottom: `1px solid ${k.border}`, background: k.bg, flexWrap: 'wrap',
    }}>
      {children}
    </div>
  );
}
