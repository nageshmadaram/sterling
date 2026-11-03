import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { KiteFooterPnl } from '../KiteFooterPnl';

let mockPositionsData: any = {net: [], day: []};
let mockLtpData: any = {};
const spyPositions = vi.fn();
const spyLtp = vi.fn();
vi.mock('../../../hooks/useKite', () => ({
  useKitePositions: (...args: any[]) => {
    spyPositions(...args); return {data: mockPositionsData};
  },
  useKiteLtp: (...args: any[]) => {
    spyLtp(...args); return {data: mockLtpData};
  },
}));

beforeEach(() => {
  mockPositionsData = {net: [], day: []};
  mockLtpData = {};
  vi.clearAllMocks();
});

describe('isolated Kite footer P&L', () => {
  it('keeps the footer empty without positions', () => {
    render(<KiteFooterPnl onOpenPositions={() => {}} />);
    expect(screen.queryByRole('button', {name:/P&L/i})).toBeNull();
  });
  it('uses a slower broker refresh but preserves live WebSocket mark and exact P&L', () => {
    mockPositionsData = {net: [{exchange:'BFO',tradingsymbol:'SENSEX26CE',
      quantity:340, pnl:-10737, last_price:167.2, multiplier:1}], day:[]};
    mockLtpData = {'BFO:SENSEX26CE': {last_price:207.3}};
    const onOpen = vi.fn();
    render(<KiteFooterPnl onOpenPositions={onOpen} />);
    expect(spyPositions).toHaveBeenCalledWith(true, 5_000);
    expect(spyLtp).toHaveBeenCalledWith(['BFO:SENSEX26CE'], true, 30_000);
    const button = screen.getByRole('button',{name:/P&L/i});
    expect(button).toHaveTextContent('+₹2,897.00');
    fireEvent.click(button);
    expect(onOpen).toHaveBeenCalledTimes(1);
  });
  it('labels the broker figure as gross and shows no net when charges are unknown', () => {
    mockPositionsData = {net: [{exchange:'NFO',tradingsymbol:'NIFTYCE',quantity:75,pnl:500,last_price:100}], day:[]};
    render(<KiteFooterPnl onOpenPositions={() => {}} />);
    const button = screen.getByRole('button',{name:/Gross P&L/i});
    expect(button).toHaveTextContent('+₹500.00');
    expect(button.getAttribute('title')).toMatch(/before charges.*charges not known/);
    expect(screen.queryByTestId('footer-net-pnl')).toBeNull();
  });
  it('keeps the two-slot mobile P&L readout visible without fabricating zero from missing broker data', () => {
    const onOpen=vi.fn();
    render(<KiteFooterPnl compact onOpenPositions={onOpen}/>);
    const chip=screen.getByTestId('mobile-live-pnl');
    expect(chip).toHaveTextContent('Live P&L');
    expect(chip).toHaveTextContent('—');
    expect(chip).toHaveAttribute('data-pnl-state','unknown');
    expect(chip).toHaveAttribute('aria-label',expect.stringContaining('unavailable'));
    fireEvent.click(chip);
    expect(onOpen).toHaveBeenCalledTimes(1);
  });
  it('uses the existing WebSocket-adjusted gross position P&L in its mobile readout', () => {
    mockPositionsData={net:[{exchange:'NFO',tradingsymbol:'NIFTYCE',quantity:75,
      pnl:500,last_price:100,charges:25}],day:[]};
    mockLtpData={'NFO:NIFTYCE':{last_price:108}};
    render(<KiteFooterPnl compact onOpenPositions={()=>{}}/>);
    const chip=screen.getByTestId('mobile-live-pnl');
    expect(chip).toHaveTextContent('+₹1,100.00');
    expect(chip).toHaveAttribute('data-pnl-state','gain');
    expect(chip.title).toContain('before charges');
  });
  it('does not turn incomplete broker position P&L into a misleading zero', () => {
    mockPositionsData={net:[{exchange:'NFO',tradingsymbol:'NIFTYCE',quantity:75,last_price:100}],day:[]};
    render(<KiteFooterPnl compact onOpenPositions={()=>{}}/>);
    expect(screen.getByTestId('mobile-live-pnl')).toHaveTextContent('—');
  });
  it('shows net P&L when every position carries its charges', () => {
    mockPositionsData = {net: [
      {exchange:'NFO',tradingsymbol:'A',quantity:75,pnl:500,last_price:100,charges:40},
      {exchange:'NFO',tradingsymbol:'B',quantity:0,pnl:-100,last_price:50,charges:{total:20}},
    ], day:[]};
    render(<KiteFooterPnl onOpenPositions={() => {}} />);
    expect(screen.getByRole('button',{name:/Gross P&L/i})).toHaveTextContent('+₹400.00');
    expect(screen.getByTestId('footer-net-pnl')).toHaveTextContent('+₹340.00');
  });
});
