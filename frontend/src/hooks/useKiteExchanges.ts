import {useSyncExternalStore} from 'react';
import {DEFAULT_KITE_EXCHANGES,kiteExchangeSnapshot,observeKiteExchangeStorage,type KiteExchange} from '../utils/kiteExchanges';

function subscribe(notify:()=>void) {
  const storage=(event:StorageEvent)=>{
    if(observeKiteExchangeStorage(event))notify();
  };
  window.addEventListener('kite-exchanges-changed',notify);
  window.addEventListener('storage',storage);
  return ()=>{
    window.removeEventListener('kite-exchanges-changed',notify);
    window.removeEventListener('storage',storage);
  };
}
// A primitive snapshot stays stable across renders even though the reader
// returns a new array. Listen to same-tab settings writes and other tabs.
export function useKiteExchangeSelection():{exchanges:KiteExchange[];sessionOnly:boolean} {
  const snapshot=useSyncExternalStore(subscribe,kiteExchangeSnapshot,()=> 'storage:'+DEFAULT_KITE_EXCHANGES.join(','));
  const [source,values]=snapshot.split(':');
  return{exchanges:values.split(',') as KiteExchange[],sessionOnly:source==='session'};
}
export function useKiteExchanges():KiteExchange[] {
  return useKiteExchangeSelection().exchanges;
}
