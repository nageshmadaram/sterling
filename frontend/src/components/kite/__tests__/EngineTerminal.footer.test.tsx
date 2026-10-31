import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';

vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineActivity: () => ({ data: {
    scanning: false, auto_scan: true, events: [
      { ts_ms: 1000, kind: 'scan_start', message: 'Started scan' },
      { ts_ms: 2000, kind: 'order_failed', message: 'Failed order' },
    ],
  } }),
  useEngineServerLogs: () => ({ data: { logs: [] }, error: null }),
}));
vi.mock('../../../lib/diagnostics', () => ({
  useFrontendDiagnostics: () => [],
  diagnosticBundle: () => '{}',
  redactDiagnostic: (value: string) => value,
}));
vi.mock('../../../hooks/useSavedSelection', () => ({
  useSavedSelection: (_key: string, initial: string) => React.useState(initial),
}));
vi.mock('../../../store/useStore', () => ({ useTheme: () => 'light' }));

import { EngineTerminal } from '../EngineTerminal';

beforeEach(() => { localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('terminal unified footer', () => {
  it('has one set of source and level selectors, with no duplicate toolbars', () => {
    render(<EngineTerminal />);
    const footer = screen.getByRole('contentinfo', { name: 'Terminal controls' });
    expect(within(footer).getByRole('combobox', { name: 'Log source' })).toBeVisible();
    expect(within(footer).getByRole('combobox', { name: 'Log severity' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Toggle diagnostics capture' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Download diagnostics capture' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Clear terminal display' })).toBeVisible();
    expect(document.querySelectorAll('[aria-label="Log source"]')).toHaveLength(1);
    expect(document.querySelectorAll('[aria-label="Log severity"]')).toHaveLength(1);
    expect(document.querySelectorAll('.kt-console-toolbar, .kt-console-advanced, .kt-console-filters')).toHaveLength(0);
    expect(screen.queryByText('Dismiss all')).not.toBeInTheDocument();
    expect(screen.queryByText('Views')).not.toBeInTheDocument();
  });

  it('filters by level in the footer without altering underlying events', () => {
    render(<EngineTerminal />);
    const footer = screen.getByRole('contentinfo', { name: 'Terminal controls' });
    fireEvent.change(within(footer).getByRole('combobox', { name: 'Log severity' }), { target: { value: 'ERROR' } });
    expect(screen.queryByText('Started scan')).not.toBeInTheDocument();
    expect(screen.getByText('Failed order')).toBeVisible();
    fireEvent.change(within(footer).getByRole('combobox', { name: 'Log severity' }), { target: { value: 'all' } });
    expect(screen.getByText('Started scan')).toBeVisible();
  });

  it('enables opt-in diagnostic capture when selecting a non-system source and resets it when disabled', () => {
    render(<EngineTerminal />);
    const footer = screen.getByRole('contentinfo', { name: 'Terminal controls' });
    const source = within(footer).getByRole('combobox', { name: 'Log source' }) as HTMLSelectElement;
    const capture = within(footer).getByRole('button', { name: 'Toggle diagnostics capture' });
    expect(capture).toHaveAttribute('aria-pressed', 'false');
    fireEvent.change(source, { target: { value: 'backend' } });
    expect(capture).toHaveAttribute('aria-pressed', 'true');
    expect(source.value).toBe('backend');
    fireEvent.click(capture);
    expect(capture).toHaveAttribute('aria-pressed', 'false');
    expect(source.value).toBe('engine');
  });

  it('clears the visible log without deleting captured diagnostics', () => {
    render(<EngineTerminal />);
    const clear = screen.getByRole('button', { name: 'Clear terminal display' });
    fireEvent.click(clear);
    expect(screen.queryByText('Started scan')).not.toBeInTheDocument();
    expect(screen.queryByText('Failed order')).not.toBeInTheDocument();
    expect(clear).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Download diagnostics capture' })).toBeEnabled();
  });
});
