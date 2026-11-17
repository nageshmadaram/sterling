import {StartupCurtain} from './components/StartupCurtain';
import { useLayoutEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ErrorBoundary } from './components/ErrorBoundary';
import { PublishedReleaseWatcher } from './components/PublishedReleaseWatcher';
import { useTheme } from './store/useStore';
import { useViewportScale } from './hooks/useViewportScale';
import { LoginGate } from './components/auth/LoginGate';
import { appQueryDefaults } from './utils/queryDefaults';
import { ConfirmProvider } from './components/kite/ConfirmDialog';
import './styles/product.css';
import './styles/control.css';
import './styles/sterlingExperienceV3.css';
import './styles/sterlingExperienceV3Phase2.css';
import './styles/sterlingExperienceV3Workspaces.css';
import {SterlingInformationPage} from './pages/SterlingInformationPage';
import { WorkspaceRouter } from './pages/WorkspaceRouter';
import { SkipToContent } from './components/SkipToContent';
import {useAppearance,applyAppearance,useInterfaceGuidelines} from './appearance/store';
import { syncBrowserChrome } from './utils/browserChrome';
const queryClient = new QueryClient({ defaultOptions: appQueryDefaults });

function ThemedApp() {
  const theme = useTheme();
  const appearance=useAppearance(s=>s.settings);
  useLayoutEffect(()=>{applyAppearance(appearance,theme,document.documentElement.dataset.workspace||'home');},[appearance,theme]);
  const enhanced = useInterfaceGuidelines();
  // Keeps the layout on its design width whatever the monitor hands us.
  useViewportScale();

  useLayoutEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.style.colorScheme = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.interfaceGuidelines = enhanced ? 'enabled' : 'disabled';
    if (!enhanced) {
      document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')?.setAttribute('content','#ffffff');
      return;
    }
    const frame = window.requestAnimationFrame(syncBrowserChrome);
    return () => window.cancelAnimationFrame(frame);
  }, [theme, enhanced]);

  const informationPath=window.location.pathname;
  return <>{enhanced && <SkipToContent />}{informationPath === '/about' || informationPath === '/help'
    ? <SterlingInformationPage page={informationPath === '/about' ? 'about' : 'help'}/>
    : <LoginGate><WorkspaceRouter /></LoginGate>}</>;
}

export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ConfirmProvider>
          <ThemedApp />
          <StartupCurtain queryClient={queryClient} />
          <PublishedReleaseWatcher />
        </ConfirmProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
