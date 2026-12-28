import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { useEditionStore } from '../../../../studio/editionStore';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EmaTrendOperations } from '../EmaTrendOperations';
import { emaCampaign } from '../../../../test/emaTrendFixtures';
import panelCss from '../emaTrendOperations.css?raw';

const mutate = vi.hoisted(() => vi.fn());
const state = vi.hoisted(() => ({ data: undefined as unknown }));
vi.mock('../../../../hooks/useEmaTrend', () => ({ useEmaTrendOperation: () => ({ mutate, data: state.data, isPending: false, isSuccess: Boolean(state.data), error: null }) }));

describe('EMA paper operations', () => {
  beforeEach(() => { mutate.mockClear(); state.data = undefined; });
  it('shows all-profile held and unresolved exposure and requires a second click to flatten', () => {
    const held = { ...emaCampaign('swing'), qty: 103 };
    const uncertain = { ...emaCampaign('ultra_scalping'), id: 'uncertain', qty: 7, state: 'RECOVERY_REQUIRED' };
    render(<EmaTrendOperations campaigns={[held, uncertain]} />);
    expect(screen.getByText('2 active campaigns · 110 confirmed shares · 1 pending or unresolved campaigns')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close all EMA paper campaigns' }));
    expect(mutate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm paper close all' }));
    expect(mutate).toHaveBeenCalledExactlyOnceWith('flatten');
  });
  it('cannot flatten when inventory is unavailable or in historical replay', () => {
    const { rerender } = render(<EmaTrendOperations campaigns={[emaCampaign()]} unavailable />);
    expect(screen.getByRole('button', { name: 'Close all EMA paper campaigns' })).toBeDisabled();
    rerender(<EmaTrendOperations campaigns={[emaCampaign()]} readOnly />);
    expect(screen.queryByRole('region', { name: 'EMA Trend paper operations' })).not.toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });
  it('shows individual unresolved close-all outcomes instead of claiming closure', () => {
    state.data = { status: 'UNRESOLVED', results: [{ campaign_id: 'uncertain', status: 'UNRESOLVED', reason: 'UNKNOWN settlement' }] };
    render(<EmaTrendOperations campaigns={[emaCampaign()]} />);
    expect(screen.getByText('Unresolved uncertain: UNKNOWN settlement')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('A request does not confirm closure');
  });
  it('allows cancellation without submitting an order', () => {
    render(<EmaTrendOperations campaigns={[emaCampaign()]} />);
    fireEvent.click(screen.getByRole('button', { name: 'Close all EMA paper campaigns' }));
    fireEvent.click(screen.getByRole('button', { name: 'Keep campaigns' }));
    expect(screen.queryByRole('button', { name: 'Confirm paper close all' })).not.toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });
});

it('warns when supervision is stale without disabling the emergency close request', () => {
  render(<EmaTrendOperations campaigns={[emaCampaign()]} supervision={{ status: 'STALE', age_ms: 45000, errors: [{ reason: 'quote feed unavailable' }] }} />);
  expect(screen.getByText(/Supervision: STALE/)).toHaveTextContent('45s ago');
  expect(screen.getByText(/Paper supervision needs attention/)).toBeInTheDocument();
  expect(screen.getByText('quote feed unavailable')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Close all EMA paper campaigns' })).toBeEnabled();
});

describe('EMA paper operations presentation', () => {
  it('styles warnings by tone and the confirm button as destructive, without changing any text', () => {
    state.data = { status: 'UNRESOLVED', results: [{ campaign_id: 'u1', status: 'UNRESOLVED', reason: 'UNKNOWN settlement' }] };
    render(<EmaTrendOperations campaigns={[emaCampaign()]} supervision={{ status: 'STALE', age_ms: 45000, errors: [{ reason: 'quote feed unavailable' }] }} />);
    expect(screen.getByText(/Paper supervision needs attention/)).toHaveAttribute('data-tone', 'warning');
    expect(screen.getByText('quote feed unavailable')).toHaveAttribute('data-tone', 'warning');
    expect(screen.getByText('Unresolved u1: UNKNOWN settlement')).toHaveAttribute('data-tone', 'danger');
    fireEvent.click(screen.getByRole('button', { name: 'Close all EMA paper campaigns' }));
    expect(screen.getByRole('button', { name: 'Confirm paper close all' })).toHaveAttribute('data-danger', 'true');
    expect(screen.getByRole('button', { name: 'Keep campaigns' })).not.toHaveAttribute('data-danger');
  });

  it('puts every action in one wrapping row and uses the panel class on the region', () => {
    const { container } = render(<EmaTrendOperations campaigns={[emaCampaign()]} showPause />);
    expect(screen.getByRole('region', { name: 'EMA Trend paper operations' })).toHaveClass('ema-ops');
    const actions = container.querySelector('.ema-ops-actions') as HTMLElement;
    expect(actions.querySelectorAll('button.ema-ops-btn').length).toBe(2);
  });

  it('colours tints from tokens every theme defines, never from a fixed light fallback', () => {
    // A fixed fallback such as #fdf1dc is light: on Dark it put pale amber text on a pale
    // background at 1.6:1. The tint is mixed from the ink and the page background instead.
    expect(panelCss).toContain('color-mix(in srgb, var(--k-warn-ink) 11%, var(--k-bg))');
    expect(panelCss).toContain('color-mix(in srgb, var(--k-danger-ink) 11%, var(--k-bg))');
    expect(panelCss).not.toMatch(/kite-europe/);
    expect(panelCss).not.toMatch(/background:\s*#/);
  });
});

it('retains the native confirmation through Studio and Current switching without submitting', () => {
  mutate.mockClear(); state.data = undefined;
  useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));
  render(<EmaTrendOperations campaigns={[emaCampaign()]} />);
  fireEvent.click(screen.getByRole('button',{name:'Close all EMA paper campaigns'}));
  expect(screen.getByRole('button',{name:'Confirm paper close all'})).toHaveTextContent(/^Confirm$/);
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
  expect(screen.getByRole('button',{name:'Confirm paper close all'})).toHaveTextContent('Confirm paper close all');
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
  fireEvent.click(screen.getByRole('button',{name:'Keep campaigns'}));
  expect(screen.queryByRole('button',{name:'Confirm paper close all'})).not.toBeInTheDocument();
  expect(mutate).not.toHaveBeenCalled();
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
});
