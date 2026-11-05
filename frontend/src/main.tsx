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
import './styles/stellar.css';
import './styles/stellarLayout.css';
import './styles/kiteAnimations.css';
// SDL chrome last: it must win over legacy and theme stylesheets.
import './sdl/chrome.css';
import { App } from './App';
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

createRoot(root).render(<App />);

// Dev-only visual feedback overlay (agentation): click UI elements, annotate, and copy
// structured selector context to hand to the coding agent. Lazy dynamic import + the
// import.meta.env.DEV gate keep it fully tree-shaken out of production / real-money builds,
// and it mounts in its own DOM root so it can never interfere with the trading app tree.
if (import.meta.env.DEV && new URLSearchParams(location.search).get('annotate') === '1') {
  void import('agentation').then(({ Agentation }) => {
    const host = document.createElement('div');
    host.id = 'agentation-root';
    document.body.appendChild(host);
    createRoot(host).render(<Agentation />);
  });
}
