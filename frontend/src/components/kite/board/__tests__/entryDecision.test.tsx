/**
 * Audit UI-ST-03-1: each SuperTrend signal shows why automatic entry did or did not take it.
 */
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { supertrendLegToBoard } from '../supertrendAdapter';
import { EntryDecisionChip, EntryDecisionNote } from '../EntryDecision';
import type { EngineSignalRow, OptionLeg } from '../../../../types/kiteEngine';

const NOW = Date.UTC(2026, 10, 13, 6);
const leg = (over: Partial<OptionLeg> = {}): OptionLeg => ({
  moneyness: 'ATM', option_type: 'CE', option_symbol: 'NIFTY26NOV25000CE', strike: 25000,
  expiry: '2026-11-27', lot_size: 75, premium_spot: 120, entry_sl: 100, premium_sl: 105,
  is_active: true, token: 1, ...over,
} as OptionLeg);
const row = (over: Partial<EngineSignalRow> = {}): EngineSignalRow => ({
  underlying: 'NIFTY', token: 256265, exchange: 'NFO', regime: 'BULL',
  alignment: { fast: 1, mid: 1, slow: 1 }, direction: 'long', option_type: 'CE',
  legs: [leg()], spot: 25010, stop_loss: 24900, score: 85, timestamp_ms: Date.UTC(2026, 10, 13, 4),
  is_active: true, is_fresh: true, source: 'spot', horizon_mode: 'swing',
  signal_timeframe_minutes: 60, ...over,
} as EngineSignalRow);

const blocked = {
  outcome: 'blocked' as const, code: 'daily_loss',
  reason: 'The daily loss limit was reached; no new entries today.',
  detail: 'NIFTY: daily loss ₹1600 (realized+unrealized) ≥ ₹1500 — new entries halted for today',
  decided_ms: NOW,
};

describe('supertrend adapter carries the entry decision', () => {
  it('maps the server decision onto every leg', () => {
    const s = supertrendLegToBoard(row({ entry_decision: blocked }), leg(), 0, { nowMs: NOW });
    expect(s.entryDecision).toEqual({
      outcome: 'blocked', code: 'daily_loss', reason: blocked.reason, detail: blocked.detail, decidedMs: NOW,
    });
  });

  it('leaves it unset when the server recorded none', () => {
    const s = supertrendLegToBoard(row(), leg(), 0, { nowMs: NOW });
    expect(s.entryDecision).toBeNull();
  });
});

describe('entry decision UI', () => {
  const d = { outcome: 'blocked' as const, code: 'daily_loss', reason: blocked.reason, detail: blocked.detail, decidedMs: NOW };

  it('row chip names the outcome and carries the plain reason', () => {
    render(<EntryDecisionChip decision={d} />);
    const chip = screen.getByTestId('entry-decision');
    expect(chip).toHaveTextContent('ALGO BLOCKED');
    expect(chip.getAttribute('aria-label')).toContain('daily loss limit');
  });

  it('draws the blocked chip text in the readable warn ink while its border stays a pale amber tint', () => {
    // The plain amber is about 2:1 as text on a white page; as a border or tint it is what makes
    // the ink readable on top. Only the text colour changes.
    render(<EntryDecisionChip decision={d} />);
    const chip = screen.getByTestId('entry-decision');
    expect(chip).toHaveStyle({ color: 'var(--k-warn-ink)' });
    expect(chip.style.border).toContain('--k-amber');
  });

  it('keeps entered and failed chips in their own green and red', () => {
    const { rerender } = render(<EntryDecisionChip decision={{ ...d, outcome: 'entered' }} />);
    expect(screen.getByTestId('entry-decision')).toHaveStyle({ color: 'var(--k-green)' });
    rerender(<EntryDecisionChip decision={{ ...d, outcome: 'failed' }} />);
    expect(screen.getByTestId('entry-decision')).toHaveStyle({ color: 'var(--k-red)' });
  });

  it('detail note says why, in plain words, with the engine line', () => {
    render(<EntryDecisionNote decision={d} />);
    const note = screen.getByTestId('entry-decision-note');
    expect(note).toHaveTextContent('Why automatic entry did not trade this signal');
    expect(note).toHaveTextContent(blocked.reason);
    expect(note).toHaveTextContent('Engine said:');
  });

  it('an entered signal reads as taken', () => {
    render(<EntryDecisionNote decision={{ ...d, outcome: 'entered', code: 'entered', reason: 'Automatic entry sent an order for this signal.', detail: null }} />);
    expect(screen.getByTestId('entry-decision-note')).toHaveTextContent('Automatic entry took this signal');
  });

  it('renders nothing without a decision', () => {
    const { container } = render(<><EntryDecisionChip decision={null} /><EntryDecisionNote decision={undefined} /></>);
    expect(container).toBeEmptyDOMElement();
  });
});
