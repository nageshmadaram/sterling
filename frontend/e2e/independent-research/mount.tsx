import {createRoot} from 'react-dom/client';
import {IndependentExpiryPayoffWorkbench} from '../../src/features/independent-research/IndependentExpiryPayoffWorkbench';
import '../../src/sdl/tokens.css';
import './fixture.css';
createRoot(document.getElementById('root')!).render(<IndependentExpiryPayoffWorkbench/>);
