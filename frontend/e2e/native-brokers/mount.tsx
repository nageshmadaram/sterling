import {createRoot} from 'react-dom/client';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {useState} from 'react';
import {ResearchSourceShell} from '../../src/features/brokers/ResearchSourceShell';
import {BrokerAccessPanel} from '../../src/features/brokers/BrokerAccessPanel';
import {ConfirmProvider} from '../../src/components/kite/ConfirmDialog';
import {useExperienceOptions} from '../../src/store/useExperienceOptions';
import {AUTH_EXPIRED_EVENT} from '../../src/utils/liveSync';
import {api} from '../../src/utils/api';
import {themeCss} from '../../src/styles/theme';
import '../../src/sdl/tokens.css';
const style=document.createElement('style');style.textContent=themeCss()+`body{margin:0;background:var(--k-surface-sunken);color:var(--k-ink-1);font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}main{max-width:1480px;margin:0 auto;padding:24px}button,input,select{font:inherit}*{box-sizing:border-box}.synthetic-controls{padding:12px;font-size:12px;display:flex;gap:12px;flex-wrap:wrap} @media(max-width:650px){main{padding:8px}}`;document.head.appendChild(style);
const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
useExperienceOptions.setState({options:{...useExperienceOptions.getState().options,extendedVersionEnabled:true}});
function App(){const [admin,setAdmin]=useState(false);return <QueryClientProvider client={client}><ConfirmProvider><div className="synthetic-controls"><strong>Synthetic fixture · no real broker access</strong><button onClick={async()=>{await api.post('/api/v1/fixture/owner/bob');window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));client.clear();}}>Fixture switch Sterling user</button><button onClick={async()=>{await api.post('/api/v1/fixture/owner/default');client.clear();setAdmin(true);}}>Fixture administrator</button></div><main>{admin?<BrokerAccessPanel/>:<ResearchSourceShell><p>Existing Kite research is available from its original account flow.</p></ResearchSourceShell>}</main></ConfirmProvider></QueryClientProvider>;}
createRoot(document.getElementById('root')!).render(<App/>);
