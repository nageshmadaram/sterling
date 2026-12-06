import {createRoot} from 'react-dom/client';
import {PcrFrozenStudy} from '../../src/features/options-intelligence/PcrFrozenStudy';
import '../../src/sdl/tokens.css';
import '../../src/features/options-intelligence/pcrResearchRadar.css';
import './fixture.css';
createRoot(document.getElementById('root')!).render(<main style={{maxWidth:1000,margin:'auto',padding:8}}><PcrFrozenStudy scope={{account:'fixture',underlying:'NIFTY',venue:'NFO'}}/></main>);
