import {createRoot} from 'react-dom/client';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {OptionsIntelligencePane} from '../../src/features/options-intelligence/OptionsIntelligencePane';
import {KiteExchangeSettingsCard} from '../../src/components/kite/KiteExchangeSettingsCard';
import {useExperienceOptions} from '../../src/store/useExperienceOptions';
import '../../src/sdl/tokens.css';
import './fixture.css';
const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
const options=useExperienceOptions.getState().options;
useExperienceOptions.setState({options:{...options,extendedVersionEnabled:true,featureVersions:{pcr:'enhanced',chain:'enhanced',fno:'enhanced'}}});
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}>
  <button onClick={()=>client.setQueryData(['kite-status'],{account_id:'broker-b',connected:true})}>Fixture switch account</button>
  <button onClick={()=>client.setQueryData(['kite-options-intelligence','broker-a','instruments','NFO'],(data:any)=>({...data,account_id:'broker-b'}))}>Fixture change cached master account</button>
  <button onClick={()=>client.setQueryData(['kite-research-option-chain','broker-a','SENSEX'],(data:any)=>({...data,account_id:'broker-b'}))}>Fixture change cached chain account</button>
  <KiteExchangeSettingsCard/><OptionsIntelligencePane/>
</QueryClientProvider>);
