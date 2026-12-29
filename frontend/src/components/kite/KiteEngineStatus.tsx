import {useEngineActivity} from '../../hooks/useSterlingKiteEngine';
import {useScanStatus} from '../../hooks/useScanStatus';
import {useLiveSignalCount} from '../../store/useLiveSignalCount';
/** The same engine observation and setup count used by the native footer. */
export function KiteEngineStatus(){
 const activity=useEngineActivity(),scan=useScanStatus(),count=useLiveSignalCount(s=>s.count);
 return <span className="su-status-engine">{count>0&&<span>{count} setups</span>}<span>{scan.scanning?scan.engineLabel??'Scanning':!activity.data?'Engine status unavailable':activity.data.auto_scan?'Auto scan':'Manual scan'}</span>{activity.data?.market_open===false&&<span>Market closed</span>}</span>;
}
