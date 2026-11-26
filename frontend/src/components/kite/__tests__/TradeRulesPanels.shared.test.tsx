/**
 * The Manual Trade / Algo Trade split is only honest if the shared settings say so.
 *
 * These pages exist so a reader knows which rules apply to them — that was the whole
 * point of replacing the single filtered page. But stop_mode, expiry_square_off_days
 * and time_stop_bars are ONE stored value rendered on both (registry.ts marks all
 * three applies:'both'), so setting a stop mode for your own hand-placed buys also
 * moves it for the algo. The disclosure that said so was dropped in the settings
 * rework, which turned the split itself into the misleading part.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import React from 'react';
import {
  ManualRulesPanel, AutomaticRulesPanel, bindingLotsNote, bindingDailyLossNote,
} from '../TradeRulesPanels';
import { useEngineConfigDraft } from '../config/engineConfigDraft';

let cfg: Record<string, unknown>;
let readiness: unknown;
// The Algo page reads the staged engine config (useEngineConfig), not useConfigPatch.
let engineCfg: Record<string, unknown> = {};
const patch = vi.fn();

vi.mock('../config/useConfigPatch', () => ({
  useConfigPatch: () => ({ cfg, patch, saving: false }),
}));
vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineSignals: () => ({ data: { rows: [] } }),
  useEngineConfig: () => ({ data: { auto_execute: false, ...engineCfg } }),
  usePatchEngineConfig: () => ({ mutate: vi.fn(), isPending: false }),
  useEngineReadiness: () => ({ data: readiness }),
}));
vi.mock('../../../hooks/useNavigator', () => ({
  useNavigatorConfig: () => ({ data: { record: { config: { enabled: false } } } }),
}));
vi.mock('../DirectionalModePanel', () => ({
  DirectionalModePanel: () => <div>Directional mode panel</div>,
}));
const armMaster = vi.hoisted(() => ({ arm: vi.fn(async () => true) }));
vi.mock('../../../hooks/useArmingBlockers', () => ({
  useArmMasterAuto: () => ({ arm: armMaster.arm, busy: false }),
}));
vi.mock('../../sim/StrategyModeSelector', () => ({
  StrategyModeSelector: () => <div data-testid="mode-selector-stub">Strategy mode selector</div>,
}));

beforeEach(() => {
  patch.mockClear();
  armMaster.arm.mockClear();
  useEngineConfigDraft.getState().clear();
  readiness = undefined;
  engineCfg = {};
  cfg = {
    stop_mode: 'both',
    protect_manual_orders: true,
    expiry_square_off_days: 1,
    time_stop_bars: 0,
    auto_execute: false,
    risk_sizing: true,
    risk_pct: 1,
    max_lots: 10,
    strike_moneyness: ['ATM'],
    scan_expiries_indices: ['weekly', 'monthly'],
    directional_mode: false,
    vehicle: 'otm_options',
    enabled_vehicles: ['otm_options'],
  };
});

describe('shared settings disclose that they are shared', () => {
  it('the manual page says its stop mode also moves the algo', () => {
    render(<ManualRulesPanel />);
    const notes = screen.getAllByText(/One setting, shared with/i);
    expect(notes.length).toBeGreaterThan(0);
    expect(notes.some((n) => /Algo Trade/i.test(n.textContent ?? ''))).toBe(true);
  });

  it('the algo page says its stop mode also moves the manual one', () => {
    render(<AutomaticRulesPanel />);
    const notes = screen.getAllByText(/One setting, shared with/i);
    expect(notes.length).toBeGreaterThan(0);
    expect(notes.some((n) => /Manual Trade/i.test(n.textContent ?? ''))).toBe(true);
  });

  it('never claims a page shares with itself', () => {
    render(<ManualRulesPanel />);
    for (const note of screen.getAllByText(/One setting, shared with/i)) {
      expect(note.textContent).not.toMatch(/Manual Trade/i);
    }
  });
});

// QA 1 Nov 2026 M9: the setting on this page is not always the limit that binds.
describe('effective limits', () => {
  const eff = {
    lots: { value: 1, binding: ['live day-one envelope (default: one lot per entry)'] },
    daily_loss_inr: { value: 1500, binding: ['account daily-loss hard halt'] },
  };

  it('names the binding lot cap only when it is tighter than the setting', () => {
    expect(bindingLotsNote(eff, 10)).toMatch(/1 lot per entry binds now: live day-one envelope/);
    expect(bindingLotsNote(eff, 1)).toBeNull();
    expect(bindingLotsNote(undefined, 10)).toBeNull();
  });

  it('names the binding daily loss and its source', () => {
    expect(bindingDailyLossNote(eff)).toMatch(/-₹1,500 \(account daily-loss hard halt\)/);
    expect(bindingDailyLossNote({ daily_loss_inr: { value: null, binding: [] } })).toBeNull();
  });

  it('the algo page shows the binding limits, not just its own settings', () => {
    engineCfg = { ...cfg, max_daily_loss_pct: 2 };
    readiness = { checks: { effective_limits: { data: eff } } };
    render(<AutomaticRulesPanel />);
    expect(screen.getByText(/max 1 lot \(setting 10\)/)).toBeTruthy();
    expect(screen.getByText(/2% · binds at -₹1,500/)).toBeTruthy();
    expect(screen.getByText(/Binding now: -₹1,500 \(account daily-loss hard halt\)/)).toBeTruthy();
  });
});

// Audit 2026-11-13 UI-ST-01-1 / UI-ST-01-2: arming real money from the Algo page.
describe('arming real money from the Algo page', () => {
  it('master ON goes through the guarded arm (readiness + real-money confirm), never a staged write', () => {
    render(<AutomaticRulesPanel />);
    fireEvent.click(screen.getByRole('button', { name: 'ON' }));
    expect(armMaster.arm).toHaveBeenCalledTimes(1);
    expect(useEngineConfigDraft.getState().draft).not.toHaveProperty('auto_execute');
  });

  it('master OFF needs no warning and is staged as before', () => {
    engineCfg = { auto_execute: true };
    render(<AutomaticRulesPanel />);
    fireEvent.click(screen.getByRole('button', { name: 'OFF' }));
    expect(armMaster.arm).not.toHaveBeenCalled();
    expect(useEngineConfigDraft.getState().draft).toMatchObject({ auto_execute: false });
  });

  it('ON after a staged OFF (server still ON) only undoes the staged change', () => {
    engineCfg = { auto_execute: true };
    useEngineConfigDraft.getState().stage({ auto_execute: false });
    render(<AutomaticRulesPanel />);
    fireEvent.click(screen.getByRole('button', { name: 'ON' }));
    expect(armMaster.arm).not.toHaveBeenCalled();
    expect(useEngineConfigDraft.getState().draft).toMatchObject({ auto_execute: true });
  });

  it('labels the book: LIVE real money, and says ON asks first', () => {
    render(<AutomaticRulesPanel />);
    expect(screen.getByTestId('algo-book-label').textContent).toBe('LIVE · real money');
    expect(screen.getByText(/Turning it on asks first and checks readiness/)).toBeTruthy();
  });

  it('per-strategy arming is the guarded mode selector, not one-click switches', () => {
    render(<AutomaticRulesPanel />);
    expect(screen.getByTestId('algo-strategy-modes')).toBeTruthy();
    expect(screen.getByTestId('mode-selector-stub')).toBeTruthy();
    expect(screen.queryByRole('switch', { name: /Algo Trade —/ })).toBeNull();
  });
});


describe('risk percent matches backend policy', () => {
  it('discloses the existing 2% cap and bounds the staged value', () => {
    engineCfg = { ...cfg };
    render(<AutomaticRulesPanel />);
    const input = screen.getByRole('spinbutton', { name: 'Risk percent' });
    expect(input.getAttribute('min')).toBe('0.1');
    expect(input.getAttribute('max')).toBe('2');
    expect(input.getAttribute('step')).toBe('0.1');
    expect(screen.getByText(/Allowed range: 0.1–2%/)).toBeTruthy();
    fireEvent.change(input, { target: { value: '5' } });
    expect(useEngineConfigDraft.getState().draft).toMatchObject({ risk_pct: 2 });
    fireEvent.change(input, { target: { value: '0' } });
    expect(useEngineConfigDraft.getState().draft).toMatchObject({ risk_pct: 0.1 });
    fireEvent.change(input, { target: { value: '1.3' } });
    expect(useEngineConfigDraft.getState().draft).toMatchObject({ risk_pct: 1.3 });
  });
});
