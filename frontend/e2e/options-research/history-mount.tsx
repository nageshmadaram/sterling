import {useExperienceOptions} from '../../src/store/useExperienceOptions';
import {createRoot} from 'react-dom/client';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {OptionsIntelligencePane} from '../../src/features/options-intelligence/OptionsIntelligencePane';
import '../../src/sdl/tokens.css';
import './fixture.css';
useExperienceOptions.setState(state=>({options:{...state.options,pcrVersion:'extended'}}));
const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}><main><OptionsIntelligencePane researchSurface="pcr"/></main></QueryClientProvider>);
