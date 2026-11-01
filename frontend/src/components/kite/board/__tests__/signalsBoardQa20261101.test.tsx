/**
 * Go-live QA 1 Nov 2026 — "signals and board" findings (frontend side):
 * H2 algo pick, M2 ticks, M3 no Buy on ended/broken rows, M4 cross-lane plans,
 * M5 copy, M6 stop in force, M7 delta labels, M20 Gamma units, M22 no claim.
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { supertrendLegToBoard, supertrendToBoard } from '../supertrendAdapter';
import { useBoardRowActions } from '../useBoardRowActions';
import { entryBlockReason } from '../boardTypes';
import type { BoardSignal } from '../boardTypes';
import { StrategyGuide } from '../StrategyGuide';
import { gammaMoveToBoard } from '../gammaMoveAdapter';
import { snapbackRowToBoard } from '../snapbackAdapter';
import { snapBase } from './snapbackFixture';
import type { EngineSignalRow, OptionLeg } from '../../../../types/kiteEngine';
import type { GammaMoveSnapshot, GammaSignalRow } from '../../../../hooks/useGammaMove';

const NOW = Date.UTC(2026, 10, 2, 6);
const leg = (over: Partial<OptionLeg> = {}): OptionLeg => ({
  moneyness: 'ATM', option_type: 'CE', option_symbol: 'INFY26NOV1200CE', strike: 1200,
  expiry: '2026-11-26', lot_size: 400, premium_spot: 25.45, entry_sl: 20.13, premium_sl: 21.77,
  is_active: true, token: 1, ...over,
} as OptionLeg);
const row = (over: Partial<EngineSignalRow> = {}): EngineSignalRow => ({
  underlying: 'INFY', token: 408065, exchange: 'NFO', regime: 'BULL',
  alignment: { fast: 1, mid: 1, slow: 1 }, direction: 'long', option_type: 'CE',
  legs: [leg()], spot: 1210, stop_loss: 1190, score: 85, timestamp_ms: Date.UTC(2026, 10, 2, 4),
  is_active: true, is_fresh: false, source: 'spot', exit_state: '0/1 red', horizon_mode: 'swing',
  signal_timeframe_minutes: 60, ...over,
} as EngineSignalRow);

function Trade({ signal }: { signal: BoardSignal }) {
  return <>{useBoardRowActions().renderTrade(signal)}</>;
}

describe('M2 premium levels on the 0.05 tick', () => {
  it('floors stops/trails and rounds entries and targets', () => {
    const s = supertrendLegToBoard(row(), leg({ premium_spot: 101.77, entry_sl: 58.92, premium_sl: 96.74,
      premium_target: 120.03 }), 0, { nowMs: NOW });
    expect(s.levels.entry).toBe(101.75);
    expect(s.levels.trail).toBe(96.7);
    expect(s.levels.stop).toBe(96.7); // stop in force = the trail here
    expect(s.levels.target).toBe(120.05);
  });
});

describe('M6 coherent stop geometry', () => {
  it('uses the stop in force and explains a missing stop and the missing target', () => {
    const s = supertrendLegToBoard(row(), leg({ entry_sl: 82.35, premium_sl: 192.5, premium_spot: 197.8 }), 0, { nowMs: NOW });
    expect(s.levels.stop).toBe(192.5);
    expect(s.levelNotes?.target?.text).toBe('Trail exit');
    const none = supertrendLegToBoard(row(), leg({ entry_sl: undefined, premium_sl: undefined }), 0, { nowMs: NOW });
    expect(none.levels.stop).toBeNull();
    expect(none.levelNotes?.stop?.hint).toMatch(/cannot be bought/);
    expect(none.executionEligible).toBe(false);
  });
});

describe('M7 signal-time vs live delta', () => {
  it('carries both, labelled, and the live underlying for the detail Greeks', () => {
    const s = supertrendLegToBoard(row(), leg({ signal_delta: 0.58 }), 0, { nowMs: NOW, spotOf: () => 1234 });
    expect(s.signalDelta).toBe(0.58);
    expect(s.liveUnderlyingPrice).toBe(1234);
    const stats = s.sections.flatMap((x) => x.stats);
    expect(stats.find((x) => x.label === 'Delta at signal')?.value).toBe('0.58');
    expect(stats.find((x) => x.label === 'Delta now (live)')).toBeTruthy();
  });
});

describe('H2 which contract the algo buys', () => {
  it('labels the algo pick and the legs it would not buy', () => {
    const r = row({ algo_pick_note: 'Automatic entry buys INFY26NOV1200CE (the listed strike nearest spot).',
      legs: [leg({ algo_pick: true }), leg({ option_symbol: 'INFY26NOV1220CE', strike: 1220, algo_pick: false })] });
    const [parent] = supertrendToBoard([r], { nowMs: NOW });
    const [pick, other] = parent.children!;
    expect(pick.algoPick).toBe(true);
    expect(pick.flags?.some((f) => f.label === 'ALGO PICK')).toBe(true);
    expect(other.algoPick).toBe(false);
    const flag = other.flags?.find((f) => f.label === 'NOT ALGO PICK');
    expect(flag?.hint).toContain('INFY26NOV1200CE');
  });
});

describe('M3 ended / broken / historical rows offer no Buy', () => {
  it('disables Buy on a running leg whose live price is through its trail', () => {
    const s = supertrendLegToBoard(row(), leg(), 0, { nowMs: NOW,
      quotes: { 'NFO:INFY26NOV1200CE': { last_price: 21.5 } } });
    expect(s.status).not.toBe('ended');
    expect(entryBlockReason(s)).toMatch(/trailing stop/);
    render(<Trade signal={s} />);
    const b = screen.getByRole('button', { name: 'B' });
    expect(b).toBeDisabled();
    expect(b.getAttribute('title')).toMatch(/trailing stop/);
  });

  it('gives ended and historical rows a reason', () => {
    const ended = supertrendLegToBoard(row({ is_active: false, exit_reason: 'trail breach (≤ 21.75)' }),
      leg({ is_active: false, premium_sl: 21.75 }), 0, { nowMs: NOW });
    expect(entryBlockReason(ended)).toMatch(/ended.*Stop hit 21.75/);
    expect(entryBlockReason({ ...ended, status: 'armed', historical: true })).toMatch(/read-only/);
  });
});

describe('M4 one contract, two lanes', () => {
  it('says where the other lane plan is', () => {
    const swing = row({ timestamp_ms: Date.UTC(2026, 10, 2, 5, 45) });
    const intraday = row({ horizon_mode: 'intraday', signal_timeframe_minutes: 15, view_only: true,
      timestamp_ms: Date.UTC(2026, 10, 2, 6, 45), legs: [leg({ premium_spot: 24.6 })] });
    const board = supertrendToBoard([swing, intraday], { nowMs: NOW });
    const a = board[0].children![0].flags?.find((f) => f.label === 'OTHER LANE');
    const b = board[1].children![0].flags?.find((f) => f.label === 'OTHER LANE');
    expect(a?.hint).toMatch(/15m.*view only.*24\.60/);
    expect(b?.hint).toMatch(/60m.*25\.45/);
  });
});

describe('M5 strategy copy matches the long-only lane', () => {
  it('does not promise puts on downtrends', () => {
    render(<StrategyGuide engine="supertrend" />);
    expect(screen.queryByText(/or a put when they turn down/)).toBeNull();
    expect(screen.getByText(/long-only/)).toBeInTheDocument();
  });
});

describe('M20 Gamma units', () => {
  it('labels the swing stop as an underlying spot level and explains HOI', () => {
    const sig: GammaSignalRow = {
      id: 'g1', state: 'armed', tier: 'ENTRY', at_ms: 1000, underlying: 'RELIANCE', reason: 'E1',
      warnings: [], list_name: 'BREAKOUT-CE', tag: 'HOI-2', strong: false,
      instrument: { instrument_id: '1', tradingsymbol: 'RELIANCE26NOV1900CE', option_type: 'CE', strike: 1900,
        expiry: '2026-11-26', lot_size: 500, tick_size: 0.05, exchange: 'NFO' },
      watch: { underlying_token: 1, ref_price: 1890, zone_edge: 1880.67, atr_pct: 2, oi: 1, candidates_n: 2,
        dte: 17, build_oi: 1, chain_ltp: 19.2 },
      metrics: {}, gates: { passes: [], gate_reasons: [], gate_unknown: [] },
      levels: { ltp: 19.2, entry: 19.2, stop: null, t1: 23, t2: 27 },
    } as unknown as GammaSignalRow;
    const [s] = gammaMoveToBoard({ day: 'd', today: 'd', historical: false, candidates: [sig], positions: [] } as unknown as GammaMoveSnapshot);
    expect(s.levelNotes?.stop?.text).toBe('Spot < 1880.67');
    expect(s.levelNotes?.stop?.hint).toMatch(/not a premium/);
    const rank = s.sections.flatMap((x) => x.stats).find((x) => x.label === 'Contract rank');
    expect(rank?.hint).toMatch(/open-interest/);
  });
});

describe('M22 no hard-coded performance claim', () => {
  it('runner copy states a rule, not an out-of-sample return', () => {
    const s = snapbackRowToBoard({ ...snapBase, runner_premium: 700, trading_mode: 'swing' } as never);
    const hint = s.flags?.find((f) => f.label.startsWith('runs above'))?.hint ?? '';
    expect(hint).not.toMatch(/3\.46|4\.03|409 entry days/);
    expect(hint).toMatch(/evidence/);
  });
});
