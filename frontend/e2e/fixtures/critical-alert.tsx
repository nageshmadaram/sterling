/** Isolated browser fixture: every API call is replaced with synthetic data. */
import React from 'react';
import {createRoot} from 'react-dom/client';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {api} from '../../src/utils/api';
import {NotificationBell} from '../../src/components/kite/NotificationCentre';
import {applyAppearance,DEFAULT_APPEARANCE} from '../../src/appearance/store';
import {installThemeStylesheet} from '../../src/styles/installThemeStylesheet';
import '../../src/sdl/tokens.css';
import '../../src/sdl/components/sdl.css';
import '../../src/styles/magic.css';
import '../../src/styles/stellar.css';
import '../../src/sdl/chrome.css';
const query=new URLSearchParams(location.search);
const theme=query.get('theme')||'default';
const dark=theme==='dark'||theme.endsWith('-dark');
document.documentElement.dataset.theme=dark?'dark':'light';
installThemeStylesheet();
applyAppearance({...DEFAULT_APPEARANCE,preset:theme==='dark'?'':theme,base:dark?'dark':'light'},dark?'dark':'light');
const sample={id:'SYNTHETIC-ALERT',uid:'preview',severity:'CRITICAL',category:'test',title:'Check position protection',what_happened:'Synthetic alert for layout testing only.',trading_blocked:true,affected:['Demo account'],next_action:'Open Sterling and the broker app. Confirm every position is protected before anything else.'+(query.has('long')?' Additional synthetic instructions.'.repeat(100):''),created_at_ms:1,acknowledged:false,escalations:2,first_delivered_ms:0};
const count=query.has('many')?45:2;
const data={items:Array.from({length:count},(_,i)=>({...sample,id:`SYNTHETIC-${i}`,title:i===0?sample.title:`Synthetic critical alert ${i+1}`})),unacknowledged:count,critical_unacknowledged:count};
api.get=async <T,>()=>data as T;
api.post=async <T,>(_path:string,payload?:unknown)=>{
 await new Promise(resolve=>setTimeout(resolve,700));
 if(query.has('ack-fails'))throw new Error('Synthetic acknowledgement failure');
 const ids=(payload as {ids?:string[]})?.ids;
 const all=(payload as {all?:boolean})?.all;
 for(const item of data.items)if(all||ids?.includes(item.id))item.acknowledged=true;
 data.unacknowledged=data.critical_unacknowledged=data.items.filter(x=>!x.acknowledged).length;
 return {acknowledged:1,unacknowledged:data.unacknowledged,critical_unacknowledged:data.critical_unacknowledged} as T;
};
const styles=`body{margin:0;background:var(--k-bg);color:var(--k-text);font-family:system-ui,sans-serif}.preview-shell{height:100dvh;transform:translateZ(0);overflow:hidden}.preview-content{padding:24px}.preview-content p{color:var(--k-dim)}.preview-footer{position:fixed;bottom:0;inset-inline:0;height:36px;background:var(--k-surface-2);border-top:1px solid var(--k-border);display:flex;align-items:center;justify-content:space-around}.preview-mobile{display:none}@media(max-width:900px){.preview-footer{display:none}.preview-mobile{display:flex;position:fixed;bottom:0;inset-inline:0;height:72px;background:var(--k-surface-2);border-top:1px solid var(--k-border);justify-content:space-around;align-items:center}}`;
function Fixture(){return <QueryClientProvider client={new QueryClient()}><style>{styles}</style><div className="preview-shell"><main className="preview-content"><h1>Alerts preview</h1><p>Synthetic data · no broker connection</p><NotificationBell/></main><nav className="mobile-pane-tabs preview-mobile" aria-label="Preview bottom navigation"><span>Home</span><span>Signals</span><span>Status</span></nav><footer className="sterling-workspace-footer preview-footer">Workspace footer</footer></div></QueryClientProvider>}
createRoot(document.getElementById('root')!).render(<Fixture/>);
