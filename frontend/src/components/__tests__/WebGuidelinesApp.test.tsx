import { afterEach, describe, expect, it, vi } from 'vitest';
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
  vi.restoreAllMocks();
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

  it('skips the header and ignores retained, inert media workspaces', () => {
    render(<><SkipToContent /><div className="workspace-shell"><header><button>Navigation</button></header>
      <div inert><main>Inactive player</main></div><main>Active workspace</main></div></>);
    fireEvent.click(screen.getByRole('link', { name: 'Skip to main content' }));
    expect(screen.getByText('Active workspace')).toHaveFocus();
    expect(screen.getByText('Inactive player')).not.toHaveFocus();
  });

  it('follows the active theme token in the browser chrome', () => {
    const meta = document.createElement('meta');
    meta.name = 'theme-color';
    document.head.appendChild(meta);
    // jsdom does not resolve custom properties; real color resolution is also
    // checked by the browser matrix. Verify that the computed color is used.
    const computed = window.getComputedStyle;
    vi.spyOn(window, 'getComputedStyle').mockImplementation(element => element.tagName === 'SPAN'
      ? { backgroundColor: 'rgb(18, 52, 86)' } as CSSStyleDeclaration : computed(element));
    syncBrowserChrome();
    expect(meta.content).toBe('rgb(18, 52, 86)');
  });

  it('uses an opaque surface without creating a probe or rewriting the same theme color', () => {
    const meta = document.createElement('meta');
    meta.name = 'theme-color';
    meta.content = 'rgb(18, 52, 86)';
    document.head.appendChild(meta);
    render(<main className="workspace-shell" style={{ backgroundColor: meta.content }}/>);
    const mutations = new MutationObserver(() => {});
    mutations.observe(meta, { attributes: true });
    const create = vi.spyOn(document, 'createElement');
    syncBrowserChrome();
    expect(create).not.toHaveBeenCalledWith('span');
    expect(mutations.takeRecords()).toHaveLength(0);
    mutations.disconnect();
  });

  it('does not restrict pinch zoom or force mobile autofocus', () => {
    expect(indexHtml).not.toMatch(/user-scalable\s*=\s*no|maximum-scale\s*=\s*1/i);
    expect(loginSource).toContain('autoFocus={!enhanced}');
    expect(loginSource).toContain('name={enhanced ? "username" : undefined}');
    expect(loginSource).toContain('name={enhanced ? "password" : undefined}');
    expect(loginSource).toContain('disabled={submitting || (!enhanced');
  });

  it('installs shared focus, touch, and theme contracts on every route', () => {
    expect(mainSource).toContain("import './styles/webInterfaceGuidelines.css'");
    expect(appSource).toContain('enhanced && <SkipToContent />');
    expect(workspaceSource).toContain('document.title =');
    expect(workspaceSource).toContain('syncBrowserChrome');
    expect(guidelineCss).toContain(':focus-visible');
    expect(guidelineCss).toContain('touch-action: manipulation');
    expect(guidelineCss).toContain('overscroll-behavior: contain');
    expect(guidelineCss).toContain('env(safe-area-inset-top)');
    expect(guidelineCss).toContain('font-variant-numeric: tabular-nums');
  });
});
