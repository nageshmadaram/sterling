import {createRoot} from 'react-dom/client';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {OptionsIntelligencePane} from '../../src/features/options-intelligence/OptionsIntelligencePane';
import '../../src/sdl/tokens.css';
import './fixture.css';
const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}><OptionsIntelligencePane researchSurface="pcr"/></QueryClientProvider>);
