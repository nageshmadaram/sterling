import { expect, it } from 'vitest';
import terminal from '../../../pages/SimpleTerminal.tsx?raw';
import europeCss from '../../../styles/europe.css?raw';
import globalsCss from '../../../styles/globals.css?raw';
import polishCss from '../../../styles/copilotPolish.css?raw';
import profileSource from '../ProfileMenu.tsx?raw';
import watchlistSource from '../SterlingWatchList.tsx?raw';

it('removes selection underlines from top-level Dashboard/PCR/Orders/Kite navigation', () => {
  expect(terminal).toContain('className="kite-topnav"');
  expect(terminal).toContain("aria-current={kiteNav === item.id ? 'page' : undefined}");
  expect(terminal).not.toContain('borderBottom: kiteNav === item.id');
  expect(terminal).toContain('fontWeight: kiteNav === item.id ? 650 : 400');
  // All three layers must agree; none may reinstate an active underline.
  expect(polishCss).toContain('.kite-topnav > button[aria-current="page"]');
  expect(polishCss).toMatch(/\.kite-topnav > button\[aria-current="page"\]\s*\{[^}]*border-bottom:\s*0 !important/s);
  expect(europeCss).toMatch(/\.kite-topnav > button\[aria-current="page"\]\s*\{[^}]*border-bottom:\s*0 !important/s);
  expect(europeCss).not.toMatch(/\.kite-topnav > button\[aria-current="page"\],[^}]*border-bottom-color:\s*var\(--k-brand\)/s);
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
  expect(profileSource).toContain('Profile &amp; security');
  expect(profileSource).toContain('profile-security-section');
  expect(profileSource).toContain('profile-sessions-section');
  expect(profileSource).toContain("'/api/v1/auth/profile/security'");
  expect(profileSource).toContain("'/api/v1/auth/profile/revoke-sessions'");
  expect(profileSource).toContain('ProfilePhotoCropper');
  expect(globalsCss).toContain('body > .sterling-profile-modal > .profile-panel');
  expect(globalsCss).toContain('max-height: calc(100dvh - 32px) !important');
  expect(globalsCss).toContain('.sterling-profile-modal .profile-panel .profile-primary-action');
});
