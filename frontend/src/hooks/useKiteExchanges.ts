import {useSyncExternalStore} from 'react';
import {KITE_EXCHANGE_FILTER_KEY,readKiteExchanges,type KiteExchange} from '../utils/kiteExchanges';

function subscribe(notify:()=>void) {
  const storage=(event:StorageEvent)=>{
    if(event.key===null||event.key===KITE_EXCHANGE_FILTER_KEY)notify();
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
export function useKiteExchanges():KiteExchange[] {
  return useSyncExternalStore(subscribe,()=>readKiteExchanges().join(','),()=> 'NSE,NFO,BSE,BFO')
    .split(',') as KiteExchange[];
}
