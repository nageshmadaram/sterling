import React from 'react';
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import '@testing-library/jest-dom/vitest';

const pcrFetch=vi.hoisted(()=>vi.fn());
vi.mock('../../../lib/pcr/fetchPcr',()=>({
  fetchPcrDesk:(...args:unknown[])=>pcrFetch(...args),
  sessionIsoOf:(data:{asOf?:string})=>data.asOf?.slice(0,10)||'',
}));
vi.mock('../board/TodaySignalPriority',()=>({
  TODAY_STRATEGIES:['SuperTrend','Snapback','Gamma-Unwind','EMA Trend'],
  useTodaySignalPriority:()=>({
    day:'2026-11-03',olderReady:true,replay:false,
    stages:{SuperTrend:'ready',Snapback:'error','Gamma-Unwind':'ready','EMA Trend':'ready'},
  }),
}));
vi.mock('../../../hooks/useSterlingKiteEngine',()=>({
  useEngineConfig:()=>({data:{horizon_mode:'swing',scan_source:'spot',exit_mode:'one_red'}}),
}));
vi.mock('../../../hooks/useSnapback',()=>({
  useSnapbackSnapshot:()=>({data:{config:{trading_mode:'swing'}}}),
}));
import {openWorkspaceInformation,WorkspaceInformationWindow} from '../WorkspaceInformationWindow';

afterEach(()=>{cleanup();document.body.style.overflow='';});

it('does not occupy a permanent status row; opens one shared read-only window',()=>{
  render(<WorkspaceInformationWindow/>);
  expect(screen.queryByRole('dialog',{name:'KITE data and strategy information'})).toBeNull();
  act(()=>openWorkspaceInformation({section:'today'}));
  const dialog=screen.getByRole('dialog',{name:'KITE data and strategy information'});
  const grip=within(dialog).getByRole('slider',{name:'Data and strategy information window height'});
  expect(grip).toHaveAttribute('aria-valuenow','100');
  fireEvent.keyDown(grip,{key:'End'});
  expect(grip).toHaveAttribute('aria-valuenow','100');
  expect(dialog.style.getPropertyValue('--kite-sheet-height')).toBe('100dvh');
  expect(within(dialog).getByText(/3\/4 API responses/)).toBeInTheDocument();
  expect(within(dialog).getByText(/Unavailable: Snapback/)).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('tab',{name:'Strategies'}));
  expect(within(dialog).getByRole('group',{name:'Strategies'})).toBeInTheDocument();
  expect(within(dialog).getByRole('button',{name:'Sector RS'})).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button',{name:'Sector RS'}));
  expect(within(dialog).getByText(/Practice only — no real orders/)).toBeInTheDocument();
  expect(within(dialog).getByRole('button',{name:'Nifty Regime'})).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button',{name:'Nifty Regime'}));
  expect(within(dialog).getByText(/Practice only — no real orders/)).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button',{name:'Snapback'}));
  expect(within(dialog).getAllByText(/Daily regular OHLC/).length).toBeGreaterThan(0);
  expect(within(dialog).getByRole('group',{name:'Strategies'})).toHaveClass('kite-information-strategies');
  const modeTable=within(dialog).getByRole('table');
  expect(modeTable.closest('div')).toBeInTheDocument();
  expect(modeTable.closest('.strategy-mode-info')).not.toBeNull();
  expect(dialog.querySelector('.kite-sheet-body')).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole('button',{name:'Close information window'}));
  expect(screen.queryByRole('dialog',{name:'KITE data and strategy information'})).toBeNull();
});

it('places PCR freshness in the same window and never represents historical as live',()=>{
  render(<WorkspaceInformationWindow/>);
  act(()=>window.dispatchEvent(new CustomEvent('sterling-pcr-information',{detail:{
    status:'Historical PCR · 2026-11-02 · not current',
    historical:true,explanation:'Saved session, live feed unavailable',
  }})));
  act(()=>openWorkspaceInformation({section:'pcr'}));
  const dialog=screen.getByRole('dialog',{name:'KITE data and strategy information'});
  expect(within(dialog).getByText(/Historical PCR · 2026-11-02/)).toBeInTheDocument();
  expect(within(dialog).getByText(/Saved session, live feed unavailable/)).toBeInTheDocument();
  expect(within(dialog).getByRole('slider',{name:'Data and strategy information window height'})).toBeVisible();
  fireEvent.click(within(dialog).getByRole('tab',{name:'Today & history'}));
  expect(within(dialog).getByText(/history ready/)).toBeInTheDocument();
});

it('reads historical PCR provenance from the footer even without a mounted PCR desk',async()=>{
  pcrFetch.mockResolvedValueOnce({source:'snapshot',marketOpen:false,
    asOf:'2026-11-02T15:30:00+05:30',sessionPhase:'CLOSED'});
  render(<WorkspaceInformationWindow/>);
  act(()=>openWorkspaceInformation({section:'pcr'}));
  const dialog=screen.getByRole('dialog',{name:'KITE data and strategy information'});
  await waitFor(()=>expect(within(dialog).getByText(/Historical PCR · 2026-11-02 · not current/)).toBeInTheDocument());
  expect(within(dialog).getByText(/Market closed/)).toBeInTheDocument();
  expect(pcrFetch).toHaveBeenCalledWith(null);
  expect(screen.queryByRole('button',{name:/PCR data status:/})).toBeNull();
  fireEvent.click(within(dialog).getByRole('button',{name:'Close information window'}));
});
