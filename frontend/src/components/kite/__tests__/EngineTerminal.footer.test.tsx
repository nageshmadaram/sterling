import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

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
  safeDiagnosticValue: (value: unknown) => value,
  setDiagnosticDetailCapture: vi.fn(),
}));
vi.mock('../../../hooks/useSavedSelection', () => ({
  useSavedSelection: (_key: string, initial: string) => React.useState(initial),
}));
vi.mock('../../../store/useStore', () => ({ useTheme: () => 'light' }));

import { EngineTerminal } from '../EngineTerminal';

function renderTerminal(admin = false) {
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  client.setQueryData(['sterling-session-policy'], {administrator: admin});
  return render(<QueryClientProvider client={client}><EngineTerminal /></QueryClientProvider>);
}
beforeEach(() => { localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('terminal unified footer', () => {
  it('has one set of source and level selectors, with no duplicate toolbars', () => {
    renderTerminal();
    const footer = screen.getByRole('contentinfo', { name: 'Terminal controls' });
    expect(within(footer).getByRole('button', { name: 'Log source' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Log severity' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Toggle diagnostics capture' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Download diagnostics capture' })).toBeVisible();
    expect(within(footer).getByRole('button', { name: 'Clear terminal display' })).toBeVisible();
    expect(document.querySelectorAll('[aria-label="Log source"]')).toHaveLength(1);
    expect(document.querySelectorAll('[aria-label="Log severity"]')).toHaveLength(1);
    expect(document.querySelectorAll('.kt-console-toolbar, .kt-console-advanced, .kt-console-filters')).toHaveLength(0);
    expect(footer).toHaveClass('kt-console-footer');
    expect(footer).toHaveStyle({overflowX:'auto'});
    expect(within(footer).getByRole('button',{name:'Log source'})).toHaveAttribute('aria-haspopup','listbox');
    expect(within(footer).getByRole('button',{name:'Log severity'})).toHaveAttribute('aria-haspopup','listbox');
    expect(screen.queryByText('Dismiss all')).not.toBeInTheDocument();
    expect(screen.queryByText('Views')).not.toBeInTheDocument();
  });

  it('filters by level in the footer without altering underlying events', () => {
    renderTerminal();
    const footer = screen.getByRole('contentinfo', { name: 'Terminal controls' });
    fireEvent.click(within(footer).getByRole('button', { name: 'Log severity' }));
    fireEvent.click(within(screen.getByRole('listbox', {name:'Log severity'})).getByRole('option',{name:'Errors'}));
    expect(screen.queryByText('Started scan')).not.toBeInTheDocument();
    expect(screen.getByText('Failed order')).toBeVisible();
    fireEvent.click(within(footer).getByRole('button', { name: 'Log severity' }));
    fireEvent.click(within(screen.getByRole('listbox', {name:'Log severity'})).getByRole('option',{name:'All levels'}));
    expect(screen.getByText('Started scan')).toBeVisible();
  });

  it('enables opt-in diagnostic capture when selecting a non-system source and resets it when disabled', () => {
    renderTerminal();
    const footer = screen.getByRole('contentinfo', { name: 'Terminal controls' });
    const source = within(footer).getByRole('button', { name: 'Log source' });
    const capture = within(footer).getByRole('button', { name: 'Toggle diagnostics capture' });
    expect(capture).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(source);
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log source'})).getByRole('option',{name:'Backend'}));
    expect(capture).toHaveAttribute('aria-pressed', 'true');
    expect(source).toHaveTextContent('Backend');
    fireEvent.click(capture);
    expect(capture).toHaveAttribute('aria-pressed', 'false');
    expect(source).toHaveTextContent('System');
  });

  it('clears the visible log without deleting captured diagnostics', () => {
    renderTerminal();
    const clear = screen.getByRole('button', { name: 'Clear terminal display' });
    fireEvent.click(clear);
    expect(screen.queryByText('Started scan')).not.toBeInTheDocument();
    expect(screen.queryByText('Failed order')).not.toBeInTheDocument();
    expect(clear).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Download diagnostics capture' })).toBeEnabled();
  });
});

describe('terminal row inspector and authorization', () => {
  it('opens row details and distinguishes unavailable payloads from captured responses', () => {
    renderTerminal();
    fireEvent.click(screen.getByRole('button', { name: /Inspect System event: Started scan/i }));
    const details = screen.getByRole('region', {name:'Terminal event details'});
    expect(within(details).getByText('Event')).toBeVisible();
    expect(within(details).getByText('Request · headers and payload')).toBeVisible();
    expect(within(details).getByText('Response · headers and payload')).toBeVisible();
    expect(within(details).getByText('No request data recorded for this event.')).toBeVisible();
    expect(within(details).getByRole('button', { name:'Copy event details JSON' })).toBeEnabled();
  });
  it('updates backend-log permissions after the verified auth policy arrives', async () => {
    const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
    const view = render(<QueryClientProvider client={client}><EngineTerminal /></QueryClientProvider>);
    fireEvent.click(screen.getByRole('button', {name:'Toggle diagnostics capture'}));
    expect(screen.getByRole('status')).toHaveTextContent('Backend logs require an administrator account.');
    act(() => client.setQueryData(['sterling-session-policy'], {administrator:true}));
    await waitFor(() => expect(screen.queryByText(/Backend logs require an administrator account/)).not.toBeInTheDocument());
    act(() => client.setQueryData(['sterling-session-policy'], {administrator:false}));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Backend logs require an administrator account.'));
    view.unmount();
  });
  it('shows administrator restriction without falsely recording a backend crash', () => {
    renderTerminal();
    fireEvent.click(screen.getByRole('button', {name:'Toggle diagnostics capture'}));
    expect(screen.getByRole('status')).toHaveTextContent('Backend logs require an administrator account.');
    expect(screen.queryByText(/Backend logs unavailable: Error: Administrator privileges required/)).not.toBeInTheDocument();
  });
});
