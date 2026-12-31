import {useEffect} from 'react';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import {useView} from '../../store/useViewStore';
import {api} from '../../utils/api';

const base='/api/v1/kite/research-workspace/pcr/';

// The server owns timing. This heartbeat only renews the signed-in account's
// lease, including when the user is looking at another live-book screen.
export function usePcrSchedule(account:string,enabled:boolean,selected=true){
 const live=useView()==='live';
 const venues=useKiteExchanges().filter(v=>v==='NFO'||v==='BFO').join(',');
 useEffect(()=>{
  if(!enabled||!live||!account)return;
  let disposed=false,timer:ReturnType<typeof setTimeout>;
  async function renew(){
   try{
    const status=await api.get<{account_id:string;connected:boolean;board_auto?:boolean;background_modes?:string[];board_open?:string[];live_entry_authorized:false}>(
     base+'signal-status?'+new URLSearchParams({account_id:account}));
    if(disposed||status.account_id!==account||status.connected!==true||status.board_auto!==true||status.live_entry_authorized!==false)return;
    if(!selected&&!status.background_modes?.length)return;
    const exchanges=venues?venues.split(','):[];
    if(exchanges.every(v=>status.board_open?.includes(v)))
     await api.post(base+'market-schedule',{account_id:account,exchanges,action:'heartbeat'});
   }catch{ /* Board displays connection and permission errors. */ }
   finally{if(!disposed)timer=setTimeout(renew,60000);}
  }
  void renew();
  return ()=>{disposed=true;clearTimeout(timer);};
 },[account,enabled,live,venues,selected]);
}
