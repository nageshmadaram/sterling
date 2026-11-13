// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import type {FutureUnderlying} from './model';

const get=vi.hoisted(()=>vi.fn());
vi.mock('../../utils/api',()=>({api:{get}}));
import {AllFuturesBoard} from './AllFuturesBoard';

const alpha:FutureUnderlying={key:'NFO:ALPHA',underlying:'ALPHA',exchange:'NFO',expiry:'2026-11-26',contract:'ALPHANOV'};
const beta:FutureUnderlying={key:'BFO:BETA',underlying:'BETA',exchange:'BFO',expiry:'2026-11-26',contract:'BETANOV'};
function quote(price:number,close:number){
  return {last_price:price,oi:1500,
    timestamp:new Date(Date.now()-15_000).toISOString(),ohlc:{close}};
}
describe('Sterling All F&O scoped board',()=>{
  beforeEach(()=>get.mockReset());
  afterEach(()=>cleanup());

  it('scans only the passed search/exchange scope, then retains valid earlier observations when scope changes',async()=>{
    get.mockResolvedValueOnce({account_id:'broker-a',quotes:{'NFO:ALPHANOV':quote(110,100)}})
      .mockResolvedValueOnce({account_id:'broker-a',quotes:{'BFO:BETANOV':quote(95,100)}});
    const inspect=vi.fn();
    const view=render(<AllFuturesBoard accountId="broker-a" universe={[alpha]} complete={false} onInspect={inspect}/>);
    fireEvent.click(screen.getByRole('button',{name:/Scan next 1/}));
    expect((await screen.findAllByText('+10.00%')).length).toBeGreaterThan(0);
    expect(get).toHaveBeenCalledTimes(1);
    expect(get.mock.calls[0][0]).toContain('i=NFO%3AALPHANOV');
    expect(get.mock.calls[0][0]).not.toContain('BFO');
    fireEvent.click(screen.getByRole('button',{name:'Heatmap'}));
    expect(screen.getByRole('button',{name:'Heatmap'}).getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(screen.getByRole('button',{name:'Pin ALPHA NFO'}));
    expect(screen.getByRole('button',{name:'Unpin ALPHA NFO'}).getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(screen.getByRole('checkbox',{name:/Pinned only/}));
    expect(screen.getByText(/Attempted 1\/1 scoped futures/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Inspect ALPHA futures and OI'}));
    expect(inspect).toHaveBeenCalledWith('ALPHA');
    fireEvent.click(screen.getByRole('checkbox',{name:/Pinned only/}));
    view.rerender(<AllFuturesBoard accountId="broker-a" universe={[beta]} complete={false} onInspect={inspect}/>);
    expect(screen.getByText(/Attempted 0\/1 scoped futures/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/Scan next 1/}));
    await waitFor(()=>expect(get).toHaveBeenCalledTimes(2));
    expect(get.mock.calls[1][0]).toContain('i=BFO%3ABETANOV');
    expect(get.mock.calls[1][0]).not.toContain('ALPHANOV');
    expect((await screen.findAllByText('-5.00%')).length).toBeGreaterThan(0);
    view.rerender(<AllFuturesBoard accountId="broker-a" universe={[alpha,beta]} complete={false} onInspect={inspect}/>);
    expect(screen.getByText(/Attempted 2\/2 scoped futures/)).toBeTruthy();
    expect(screen.getAllByText('+10.00%').length).toBeGreaterThan(0);
    expect(screen.getAllByText('-5.00%').length).toBeGreaterThan(0);
    // The same source quotes must re-scope immediately when Pinned only changes.
    fireEvent.click(screen.getByRole('checkbox',{name:/Pinned only/}));
    expect(screen.getAllByText('+10.00%').length).toBeGreaterThan(0);
    expect(screen.queryByText('-5.00%')).toBeNull();
    expect(screen.getByText(/Attempted 1\/1 scoped futures/)).toBeTruthy();
    expect(screen.getAllByText(/Advancing/).length).toBeGreaterThan(0);
  });

  it('has no synthetic observations before broker batches, even when the full universe is present',()=>{
    render(<AllFuturesBoard accountId="broker-a" universe={[alpha,beta]} complete onInspect={()=>{}}/>);
    expect(screen.getByText(/Attempted 0\/2 scoped futures/)).toBeTruthy();
    expect(screen.queryByRole('listitem')).toBeNull();
    expect(get).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('checkbox',{name:/Pinned only/}));
    expect(screen.getByText(/No underlyings pinned/)).toBeTruthy();
    expect(get).not.toHaveBeenCalled();
  });
});
