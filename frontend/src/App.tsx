import {StartupCurtain} from './components/StartupCurtain';
import { useLayoutEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ErrorBoundary } from './components/ErrorBoundary';
import { PublishedReleaseWatcher } from './components/PublishedReleaseWatcher';
import { BackendSkewNotice } from './components/BackendSkewNotice';
import { useTheme } from './store/useStore';
import { useViewportScale } from './hooks/useViewportScale';
import { LoginGate } from './components/auth/LoginGate';
import { appQueryDefaults } from './utils/queryDefaults';
import { ConfirmProvider } from './components/kite/ConfirmDialog';
import './styles/product.css';
import { WorkspaceRouter } from './pages/WorkspaceRouter';
import { SkipToContent } from './components/SkipToContent';
import { syncBrowserChrome } from './utils/browserChrome';
const queryClient = new QueryClient({ defaultOptions: appQueryDefaults });

function ThemedApp() {
  const theme = useTheme();
  // Keeps the layout on its design width whatever the monitor hands us.
  useViewportScale();

  useLayoutEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.style.colorScheme = theme === 'light' ? 'light' : 'dark';
    const frame = window.requestAnimationFrame(syncBrowserChrome);
    return () => window.cancelAnimationFrame(frame);
  }, [theme]);

  return <><SkipToContent /><LoginGate><WorkspaceRouter /><BackendSkewNotice /></LoginGate></>;
}

export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ConfirmProvider>
          <ThemedApp />
          <StartupCurtain />
          <PublishedReleaseWatcher />
        </ConfirmProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
