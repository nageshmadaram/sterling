import {act,cleanup,renderHook} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {useKiteExchanges} from './useKiteExchanges';
import {KITE_EXCHANGE_FILTER_KEY,writeKiteExchanges} from '../utils/kiteExchanges';
afterEach(cleanup);
it('updates mounted subscribers on same-tab writes without restoring explicitly disabled BFO',()=>{
  const view=renderHook(useKiteExchanges);
  expect(view.result.current).toContain('BFO');
  act(()=>{writeKiteExchanges(['NSE','NFO']);});
  expect(view.result.current).toEqual(['NSE','NFO']);
  act(()=>{writeKiteExchanges(['BSE','BFO']);});
  expect(view.result.current).toEqual(['BSE','BFO']);
});
it('updates on cross-tab storage changes and storage clearing',()=>{
  const view=renderHook(useKiteExchanges);
  act(()=>{
    localStorage.setItem(KITE_EXCHANGE_FILTER_KEY,JSON.stringify(['BFO']));
    window.dispatchEvent(new StorageEvent('storage',{key:KITE_EXCHANGE_FILTER_KEY}));
  });
  expect(view.result.current).toEqual(['BFO']);
  act(()=>{
    localStorage.clear();
    window.dispatchEvent(new StorageEvent('storage',{key:null}));
  });
  expect(view.result.current).toContain('NFO');
});
