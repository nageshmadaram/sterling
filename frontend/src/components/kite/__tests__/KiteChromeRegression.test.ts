import { expect, it } from 'vitest';
import terminal from '../../../pages/SimpleTerminal.tsx?raw';
import europeCss from '../../../styles/europe.css?raw';
import globalsCss from '../../../styles/globals.css?raw';
import polishCss from '../../../styles/copilotPolish.css?raw';
import profileSource from '../ProfileMenu.tsx?raw';
import watchlistSource from '../SterlingWatchList.tsx?raw';

it('keeps selected Dashboard, Orders and other top-level KITE tabs underlined', () => {
  expect(terminal).toContain("borderBottom: kiteNav === item.id ? '2px solid var(--k-brand)'");
  expect(europeCss).toContain('.kite-topnav > button[aria-current="page"]');
  expect(europeCss).toContain('border-bottom-color: var(--k-brand) !important');
  expect(europeCss).not.toMatch(/\.kite-topnav > button\):hover:not\(:disabled\)\s*\{\s*background:/);
  expect(globalsCss).toContain('background: transparent !important;');
  expect(polishCss).toContain('border-bottom-color: var(--k-brand) !important');
  expect(polishCss).toContain('height: 100% !important');
  expect(polishCss).not.toContain('clearly-selected quiet pills');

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
