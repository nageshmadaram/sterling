import {useAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import { GttPane } from '../GttPane';

let mockGtts: any[] = [];
let mockAccounts: any = { active_id: 'P1', accounts: [{ id: 'P1', is_paper: true }] };
vi.mock('../../../hooks/useKite', () => ({
  useKiteGtts: () => ({ data: mockGtts }),
  useKiteAccounts: () => ({ data: mockAccounts }),
}));

// GttPane only needs to know an options modal is open/closed for this test —
// stub out the real modals so we don't have to also mock
// useModifyKiteGtt/useDeleteKiteGtt/create-form internals.
vi.mock('../CreateGttModal', () => ({ CreateGttModal: () => null }));
vi.mock('../GttOptionsModal', () => ({
  GttOptionsModal: ({ gtt }: { gtt: any }) => <div data-testid="gtt-options-modal">{gtt.id}</div>,
}));

const activeGtt = { id: 1, type: 'single', status: 'active', condition: { tradingsymbol: 'INFY', exchange: 'NSE' } };

beforeEach(() => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});
  mockGtts = [activeGtt];
});

describe('GttPane auto-close on stale target', () => {
  it('opens the options modal for the clicked GTT', () => {
    render(<GttPane />);
    fireEvent.click(screen.getByText('Options'));
    expect(screen.getByTestId('gtt-options-modal')).toHaveTextContent('1');
  });

  it('closes the options modal if the open GTT disappears from the live list (deleted elsewhere)', async () => {
    const { rerender } = render(<GttPane />);
    fireEvent.click(screen.getByText('Options'));
    expect(screen.getByTestId('gtt-options-modal')).toBeInTheDocument();

    mockGtts = [];
    rerender(<GttPane />);

    await waitFor(() => expect(screen.queryByTestId('gtt-options-modal')).not.toBeInTheDocument());
  });

  it('closes the options modal if the open GTT is no longer active (e.g. it triggered) since it was opened', async () => {
    const { rerender } = render(<GttPane />);
    fireEvent.click(screen.getByText('Options'));
    expect(screen.getByTestId('gtt-options-modal')).toBeInTheDocument();

    mockGtts = [{ ...activeGtt, status: 'triggered' }];
    rerender(<GttPane />);

    await waitFor(() => expect(screen.queryByTestId('gtt-options-modal')).not.toBeInTheDocument());
  });

  it('does not touch the modal state on initial mount when nothing is open', () => {
    render(<GttPane />);
    expect(screen.queryByTestId('gtt-options-modal')).not.toBeInTheDocument();
  });
});

describe('GttPane on a live account', () => {
  it('offers no create or options actions and says where to manage GTTs', () => {
    mockAccounts = { active_id: 'L1', accounts: [{ id: 'L1', is_paper: false }] };
    render(<GttPane />);
    expect(screen.getByRole('note').textContent).toMatch(/Modify orders and GTTs in Kite/);
    expect(screen.queryByText('Create new GTT')).toBeNull();
    expect(screen.queryByText('Options')).toBeNull();
    mockAccounts = { active_id: 'P1', accounts: [{ id: 'P1', is_paper: true }] };
  });
});
