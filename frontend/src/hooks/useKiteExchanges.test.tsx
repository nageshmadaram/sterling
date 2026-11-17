import {act,cleanup,renderHook} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {useKiteExchangeSelection,useKiteExchanges} from './useKiteExchanges';
import {DEFAULT_KITE_EXCHANGES,KITE_EXCHANGE_FILTER_KEY,readKiteExchanges,writeKiteExchanges} from '../utils/kiteExchanges';
afterEach(()=>{cleanup();vi.restoreAllMocks();writeKiteExchanges(DEFAULT_KITE_EXCHANGES);localStorage.clear();});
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
it('honors an explicit disabled venue immediately when saving fails instead of keeping old cached eligibility',()=>{
  localStorage.setItem(KITE_EXCHANGE_FILTER_KEY,JSON.stringify(DEFAULT_KITE_EXCHANGES));
  const view=renderHook(useKiteExchanges);
  vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{throw new DOMException('Fixture quota','QuotaExceededError');});
  act(()=>{writeKiteExchanges(['NSE','NFO']);});
  expect(view.result.current).toEqual(['NSE','NFO']);
  expect(readKiteExchanges()).toEqual(['NSE','NFO']);
});
it('does not crash when browser storage access itself is refused',()=>{
  vi.spyOn(window,'localStorage','get').mockImplementation(()=>{throw new DOMException('Fixture blocked','SecurityError');});
  expect(()=>readKiteExchanges()).not.toThrow();
  const view=renderHook(useKiteExchanges);
  act(()=>{writeKiteExchanges(['NSE']);});
  expect(view.result.current).toEqual(['NSE']);
});

it('reports silent discard and clears only the warning after a successful retry',()=>{
  writeKiteExchanges(DEFAULT_KITE_EXCHANGES);
  const view=renderHook(useKiteExchangeSelection);
  const setter=vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{});
  act(()=>{writeKiteExchanges(['NFO']);});
  expect(view.result.current).toEqual({exchanges:['NFO'],sessionOnly:true});
  setter.mockRestore();
  act(()=>{writeKiteExchanges(['NFO']);});
  expect(view.result.current).toEqual({exchanges:['NFO'],sessionOnly:false});
  expect(JSON.parse(localStorage.getItem(KITE_EXCHANGE_FILTER_KEY)!)).toEqual(['NFO']);
});
it('ignores no-op, unrelated and session-storage notifications after an unconfirmed write',()=>{
  writeKiteExchanges(DEFAULT_KITE_EXCHANGES);
  const view=renderHook(useKiteExchangeSelection);
  vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{throw new DOMException('Quota','QuotaExceededError');});
  act(()=>{writeKiteExchanges(['NFO']);});
  for(const init of [{key:KITE_EXCHANGE_FILTER_KEY},{key:'other'},{key:KITE_EXCHANGE_FILTER_KEY,storageArea:sessionStorage}]){
    act(()=>{window.dispatchEvent(new StorageEvent('storage',init));});
    expect(view.result.current).toEqual({exchanges:['NFO'],sessionOnly:true});
  }
});
it('reconciles a persisted change after failed saving even without a mounted subscriber',()=>{
  writeKiteExchanges(DEFAULT_KITE_EXCHANGES);
  const setter=vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{});
  writeKiteExchanges(['NFO']);setter.mockRestore();
  localStorage.setItem(KITE_EXCHANGE_FILTER_KEY,JSON.stringify(['BFO']));
  expect(readKiteExchanges()).toEqual(['BFO']);
  expect(renderHook(useKiteExchangeSelection).result.current.sessionOnly).toBe(false);
});
it('handles denied reads, isolates injected stores and returns detached arrays',()=>{
  const getter=vi.spyOn(Storage.prototype,'getItem').mockImplementation(()=>{throw new DOMException('Denied','SecurityError');});
  const choice=writeKiteExchanges(['NFO']);choice.push('BFO');
  const read=readKiteExchanges();read.push('BFO');
  expect(readKiteExchanges()).toEqual(['NFO']);
  const isolated={getItem:()=>JSON.stringify(['MCX']),setItem:vi.fn()};
  expect(readKiteExchanges(isolated)).toEqual(['MCX']);
  writeKiteExchanges(['BFO'],isolated);
  expect(readKiteExchanges(null)).toEqual(DEFAULT_KITE_EXCHANGES);
  expect(readKiteExchanges()).toEqual(['NFO']);getter.mockRestore();
  expect(renderHook(useKiteExchangeSelection).result.current).toEqual({exchanges:['NFO'],sessionOnly:false});
});
