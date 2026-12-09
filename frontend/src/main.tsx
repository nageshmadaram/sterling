import {installDiagnostics} from './lib/diagnostics';
installDiagnostics();
import React from 'react';
import { initializeAppInstall } from './store/useAppInstall';
initializeAppInstall();
import { createRoot } from 'react-dom/client';
import './sdl/tokens.css';
import './sdl/components/sdl.css';
import './styles/globals.css';
import './styles/performanceOverrides.css';
import './styles/europe.css';
import './styles/webInterfaceGuidelines.css';
import './styles/magic.css';
import './styles/meridian.css';
import './styles/stellar.css';
import './styles/stellarLayout.css';
import './styles/stellarProduct.css';
import './styles/kiteAnimations.css';
import './styles/lightV2.css';
// SDL chrome last: it must win over legacy and theme stylesheets.
import './sdl/chrome.css';
import { App } from './App';
import { recoverFromPreloadError } from './utils/chunkRecovery';
import { hasUnsavedDraft } from './components/kite/config/unsavedDraftGuard';
import { installKiteDefaultPreferences } from './utils/kiteDefaultPreferences';
import { installScrollAutohide } from './utils/scrollAutohide';
import { installTradingViewPalette } from './utils/tradingViewPalette';
import { installThemeStylesheet } from './styles/installThemeStylesheet';

// Before anything renders: this defines the tokens every component reads.
// The theme itself is chosen by store/useStore, which already owns the
// document's data-theme attribute.
installThemeStylesheet();
installKiteDefaultPreferences();
installTradingViewPalette();
installScrollAutohide();   // macOS-style: reveal scrollbars while scrolling, fade when idle

const root = document.getElementById('root');
if (!root) throw new Error('#root element not found');

window.addEventListener('vite:preloadError', (event) => {
  recoverFromPreloadError(event, hasUnsavedDraft);
});

createRoot(root).render(<App />);
