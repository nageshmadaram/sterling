import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { SkipToContent } from '../SkipToContent';
import { syncBrowserChrome } from '../../utils/browserChrome';
import appSource from '../../App.tsx?raw';
import mainSource from '../../main.tsx?raw';
import workspaceSource from '../../pages/WorkspaceRouter.tsx?raw';
import loginSource from '../auth/LoginGate.tsx?raw';
import guidelineCss from '../../styles/webInterfaceGuidelines.css?raw';
import indexHtml from '../../../index.html?raw';

afterEach(() => {
  cleanup();
  document.querySelector('meta[name="theme-color"]')?.remove();
  document.documentElement.style.removeProperty('--k-bg');
});

describe('Web Interface Guidelines: app-level contracts', () => {
  it('provides a keyboard-accessible route-aware skip link', () => {
    render(<><SkipToContent /><main><h1>Workspace</h1></main></>);
    const link = screen.getByRole('link', { name: 'Skip to main content' });
    const main = screen.getByRole('main');
    fireEvent.click(link);
    expect(main).toHaveFocus();
    expect(main).toHaveAttribute('tabindex', '-1');
    fireEvent.blur(main);
    expect(main).not.toHaveAttribute('tabindex');
  });

  it('follows the active theme token in the browser chrome', () => {
    const meta = document.createElement('meta');
    meta.name = 'theme-color';
    document.head.appendChild(meta);
    document.documentElement.style.setProperty('--k-bg', '#123456');
    syncBrowserChrome();
    expect(meta.content).toBe('#123456');
  });

  it('does not restrict pinch zoom or force mobile autofocus', () => {
    expect(indexHtml).not.toMatch(/user-scalable\s*=\s*no|maximum-scale\s*=\s*1/i);
    expect(loginSource).not.toContain('autoFocus');
    expect(loginSource).toContain('name="username"');
    expect(loginSource).toContain('name="password"');
    expect(loginSource).toContain('disabled={submitting}');
  });

  it('installs shared focus, touch, and theme contracts on every route', () => {
    expect(mainSource).toContain("import './styles/webInterfaceGuidelines.css'");
    expect(appSource).toContain('<SkipToContent />');
    expect(workspaceSource).toContain('document.title =');
    expect(workspaceSource).toContain('syncBrowserChrome');
    expect(guidelineCss).toContain(':focus-visible');
    expect(guidelineCss).toContain('touch-action: manipulation');
    expect(guidelineCss).toContain('overscroll-behavior: contain');
    expect(guidelineCss).toContain('env(safe-area-inset-top)');
    expect(guidelineCss).toContain('font-variant-numeric: tabular-nums');
  });
});
