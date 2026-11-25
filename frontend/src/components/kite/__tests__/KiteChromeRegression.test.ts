import { expect, it } from 'vitest';
import terminal from '../../../pages/SimpleTerminal.tsx?raw';
import europeCss from '../../../styles/europe.css?raw';
import systemCss from '../../../styles/copilotSystem.css?raw';
import globalsCss from '../../../styles/globals.css?raw';
import polishCss from '../../../styles/copilotPolish.css?raw';
import profileSource from '../ProfileMenu.tsx?raw';
import watchlistSource from '../SterlingWatchList.tsx?raw';
import watchlistResponsiveCss from '../watchlistResponsive.css?raw';
import workspaceSource from '../KiteLayout.tsx?raw';

it('keeps Kite orange text and underlines on every selected top-level destination', () => {
  expect(terminal).toContain('className="kite-topnav"');
  expect(terminal).toContain("aria-current={kiteNav === item.id ? 'page' : undefined}");
  expect(terminal).toContain("borderBottom: kiteNav === item.id ? '2px solid var(--k-brand)'");
  expect(terminal).toContain("color: kiteNav === item.id ? (enhanced ? 'var(--k-brand-fill)' : 'var(--k-brand)')");
  expect(terminal).toContain('fontWeight: kiteNav === item.id ? 650 : 400');
  // Inline styles and both CSS layers must agree on the bright orange underline.
  expect(polishCss).toContain('.kite-topnav > button[aria-current="page"]');
  expect(polishCss).toMatch(/\.kite-topnav > button\[aria-current="page"\]\s*\{[^}]*border-bottom:\s*2px solid var\(--k-brand\) !important/s);
  expect(europeCss).toMatch(/\.kite-topnav > button\[aria-current="page"\]\s*\{[^}]*border-bottom:\s*2px solid var\(--k-brand\) !important/s);
  expect(europeCss).toContain('color: var(--k-brand) !important;');
  expect(polishCss).not.toContain('color: var(--k-brand-fill) !important;');
  // Retain keyboard discoverability; do not replace text items with pills.
  expect(polishCss).toContain('border-radius: 0 !important;');
  expect(polishCss).toContain('height: 100% !important;');
  expect(polishCss).not.toContain('clearly-selected quiet pills');
  // Secondary tabs are a separate UI and may keep their existing style.
  expect(polishCss).toContain('.more-tabs > button[aria-selected="true"]');
  expect(globalsCss).toContain('background: transparent !important;');
});

it('never auto-focuses watchlist search on mount', () => {
  expect(watchlistSource).not.toContain('autoFocus={!compact && window.innerWidth > 900}');
  expect(watchlistSource).toContain('placeholder="Search"');
});

it('keeps Profile & Security visible, scrollable and functional on mobile', () => {
  // PR764 keeps one selected account region mounted, reached from its overview.
  expect(profileSource).toContain('Account settings');
  for (const section of ['profile', 'appearance', 'security', 'sessions']) {
    expect(profileSource).toContain(`id="sterling-profile-panel-${section}"`);
    expect(profileSource).toContain(`activeSection === '${section}'`);
  }
  expect(profileSource).toContain('aria-label="Back to account settings"');
  expect(profileSource).toContain('id="sterling-profile-panel-security"');
  expect(profileSource).toContain('id="sterling-profile-panel-sessions"');
  expect(profileSource).toContain('Username &amp; Password');
  expect(profileSource).toContain('Sessions &amp; Sign Out');
  expect(profileSource).toContain("'/api/v1/auth/profile/security'");
  expect(profileSource).toContain("'/api/v1/auth/profile/revoke-sessions'");
  expect(profileSource).toContain('ProfilePhotoCropper');
  expect(globalsCss).toContain('body > .sterling-profile-modal > .profile-panel');
  expect(globalsCss).toContain('max-height: calc(100dvh - 32px) !important');
  expect(globalsCss).toContain('.sterling-profile-modal .profile-panel .profile-primary-action');
});

it('reflows the watchlist by pane width and prevents overlapping actions', () => {
  expect(watchlistResponsiveCss).toContain('container: sterling-watchlist / inline-size;');
  expect(watchlistResponsiveCss).toContain('@container sterling-watchlist (max-width: 540px)');
  expect(watchlistResponsiveCss).toContain('@container sterling-watchlist (max-width: 420px)');
  expect(watchlistResponsiveCss).toContain('@container sterling-watchlist (max-width: 320px)');
  expect(watchlistResponsiveCss).toContain('.mw-item .mw-actions');
  expect(watchlistResponsiveCss).toContain('grid-column: 1 / -1;');
  expect(watchlistResponsiveCss).toContain('flex-wrap: wrap;');
  expect(watchlistResponsiveCss).toContain('.watchlist-depth-columns');
  expect(watchlistResponsiveCss).toContain('@media (hover: none)');
  expect(watchlistSource).toContain('className="sterling-watchlist"');
  expect(watchlistSource).toContain('className="mw-symbol"');
  expect(watchlistSource).toContain('className="watchlist-quote-detail"');
});

it('uses a single neutral dock separator rather than wide orange resize bands', () => {
  expect(workspaceSource).toContain('.kw-resizer:hover,.kw-resizer[data-active="true"] { background:transparent; box-shadow:none; }');
  expect(workspaceSource).toContain('.kw-resizer::after');
  expect(workspaceSource).toContain("borderRight: (slot === 'left'");
  expect(workspaceSource).toContain("borderTop: slot === 'bottom'");
  expect(workspaceSource).toContain('container: sterling-dock / inline-size;');
  expect(workspaceSource).toContain('@container sterling-dock (max-width: 460px)');
  expect(workspaceSource).toContain('@container sterling-dock (max-width: 330px)');
  expect(workspaceSource).toContain('className="kw-pane-slot-label"');
});

it('theme overrides cannot restore thick outlines or panel shadows on workspace docks', () => {
  expect(polishCss).toContain('.workspace-shell.is-kite .sterling-workspace-shell .kw-pane {');
  expect(systemCss).toContain('.workspace-shell.is-kite .sterling-workspace-shell .kw-pane {');
  expect(europeCss).toContain('[data-appearance="europe"] .workspace-shell.is-kite .sterling-workspace-shell .kw-pane {');
  for (const themeCss of [polishCss, systemCss, europeCss]) {
    const dockRule = themeCss.split('.sterling-workspace-shell .kw-pane {')[1]?.split('}')[0];
    expect(dockRule).toBeTruthy();
    expect(dockRule).toContain('border: 0 !important;');
    expect(dockRule).toContain('box-shadow: none !important;');
    expect(dockRule).toContain('border-radius: 0 !important;');
  }
});
