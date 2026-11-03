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
  it('renders a pinned mobile chip with an unavailable placeholder when broker values are absent',()=>{
    const open=vi.fn();
    render(<KiteFooterPnl compact onOpenPositions={open}/>);
    const chip=screen.getByTestId('mobile-live-pnl');
    expect(chip).toHaveTextContent('Live P&L');
    expect(chip).toHaveTextContent('—');
    expect(chip).toHaveAttribute('data-pnl-state','unknown');
    expect(chip.getAttribute('aria-label')).toContain('unavailable');
    fireEvent.click(chip);
    expect(open).toHaveBeenCalledOnce();
  });
  it('uses the existing live quote-adjusted P&L in the mobile two-slot readout',()=>{
    mockPositionsData={net:[{exchange:'BFO',tradingsymbol:'SENSEX26CE',
      quantity:340,pnl:-10737,last_price:167.2,multiplier:1}],day:[]};
    mockLtpData={'BFO:SENSEX26CE':{last_price:207.3}};
    render(<KiteFooterPnl compact onOpenPositions={()=>{}}/>);
    const chip=screen.getByTestId('mobile-live-pnl');
    expect(chip).toHaveTextContent('+₹2,897.00');
    expect(chip).toHaveAttribute('data-pnl-state','gain');
    expect(chip.getAttribute('title')).toMatch(/before charges/);
  });
  it('does not mistake a missing broker P&L field for a true zero',()=>{
    mockPositionsData={net:[{exchange:'NFO',tradingsymbol:'NIFTYCE',
      quantity:75,last_price:100}],day:[]};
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
