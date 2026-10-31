import { describe, expect, it } from 'vitest';
import { supertrendLegToBoard, supertrendToBoard } from '../supertrendAdapter';
import { LONG_ONLY_LABEL, modePillTitle } from '../SignalBoard';
import type { EngineSignalRow, OptionLeg } from '../../../../types/kiteEngine';

const at = Date.UTC(2026, 9, 26, 4, 45);
const leg = { option_symbol: 'A-CE', option_type: 'CE', moneyness: 'ATM', strike: 100,
  expiry: '2026-12-31', premium_spot: 100, entry_sl: 90, is_active: true,
  signal_timestamp_ms: at } as OptionLeg;
const row = { underlying: 'A', exchange: 'NFO', source: 'confluence', horizon_mode: 'swing',
  direction: 'long', option_type: 'CE', timestamp_ms: at, legs: [leg],
  is_active: true, is_fresh: true } as EngineSignalRow;

describe('forming-bar (developing) confluence', () => {
  const developing = { ...row, developing: true, is_active: false, is_fresh: false,
    legs: [{ ...leg, is_active: false }] } as EngineSignalRow;

  it('is a preview, not a ready or ended trade', () => {
    const board = supertrendLegToBoard(developing, developing.legs[0], 0, { nowMs: at });
    expect(board.status).toBe('watching');
    expect(board.executionEligible).toBe(false);
    expect(board.flags?.map(flag => flag.label)).toContain('DEVELOPING');
  });

  it('is never execution-eligible even if a stale cache marked it active', () => {
    const forced = { ...developing, is_active: true, legs: [leg] } as EngineSignalRow;
    expect(supertrendLegToBoard(forced, leg, 0, { nowMs: at }).executionEligible).toBe(false);
  });

  it('leaves a closed-bar row actionable', () => {
    const board = supertrendLegToBoard(row, leg, 0, { nowMs: at });
    expect(board.status).toBe('armed');
    expect(board.flags?.map(flag => flag.label)).not.toContain('DEVELOPING');
  });
});

describe('long-only lane label', () => {
  it('carries the direction policy onto the lane and its contracts', () => {
    const [board] = supertrendToBoard([{ ...row, direction_policy: 'long_only' }], { nowMs: at });
    expect(board.directionPolicy).toBe('long_only');
    expect(board.children?.every(child => child.directionPolicy === 'long_only')).toBe(true);
    expect(modePillTitle(board)).toContain(`Direction: ${LONG_ONLY_LABEL}`);
    expect(LONG_ONLY_LABEL).toBe('long-only (CE)');
  });

  it('says nothing about direction when the row has no policy', () => {
    const [board] = supertrendToBoard([row], { nowMs: at });
    expect(board.directionPolicy).toBeUndefined();
    expect(modePillTitle(board)).toBe('Trading mode');
  });
});
