import {act,cleanup,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {StellarPositionDepth} from '../StellarPositionDepth';

afterEach(()=>{cleanup();vi.useRealTimers();});
const quote={depth:{buy:[{price:100.25,quantity:75},{price:0,quantity:0}],sell:[{price:100.5,quantity:50}]}};
it('renders only the existing bid/ask levels and keeps a missing side explicit',()=>{
  render(<StellarPositionDepth quote={quote} updatedAt={Date.now()}/>);
  const table=screen.getByRole('table');expect(table).toHaveTextContent('100.25');expect(table).toHaveTextContent('100.50');expect(table).toHaveTextContent('75');expect(table).toHaveTextContent('50');
  expect(table).not.toHaveTextContent('0.00');expect(screen.getAllByRole('row')).toHaveLength(3);expect(table).toHaveTextContent('—');
});
it('does not synthesize a zero price or a depth table without a broker ladder',()=>{
  render(<StellarPositionDepth quote={{}} updatedAt={Date.now()}/>);expect(screen.getByText('Market depth unavailable')).toBeInTheDocument();expect(screen.queryByRole('table')).toBeNull();
});
it('keeps cached levels with an explicit failed-refresh warning and a working retry',()=>{
  const retry=vi.fn();render(<StellarPositionDepth quote={quote} error={new Error('Offline')} updatedAt={Date.now()} retry={retry}/>);
  expect(screen.getByRole('alert')).toHaveTextContent('last known snapshot');expect(screen.getByRole('table')).toHaveTextContent('100.25');
  screen.getByRole('button',{name:'Retry Full quote'}).click();expect(retry).toHaveBeenCalledOnce();
});
it('expires quote confidence after 35 seconds without deleting observed levels',()=>{
  vi.useFakeTimers();vi.setSystemTime(new Date('2026-11-07T12:00:00Z'));render(<StellarPositionDepth quote={quote} updatedAt={Date.now()}/>);
  expect(screen.getByText('Broker snapshot')).toBeInTheDocument();act(()=>vi.advanceTimersByTime(35_000));
  expect(screen.getByText('Last known snapshot')).toBeInTheDocument();expect(screen.getByRole('table')).toHaveTextContent('100.25');
});
