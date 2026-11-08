import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { KiteMobileAppCodeHandoff } from '../KiteMobileAppCodeHandoff';

const originalUserAgent = Object.getOwnPropertyDescriptor(navigator, 'userAgent');
function setUserAgent(value: string) {
  Object.defineProperty(navigator, 'userAgent', { configurable: true, value });
}
afterEach(() => {
  cleanup();
  if (originalUserAgent) Object.defineProperty(navigator, 'userAgent', originalUserAgent);
  else Reflect.deleteProperty(navigator, 'userAgent');
});

it('does not render either shortcut on desktop', () => {
  setUserAgent('Mozilla/5.0 (X11; Linux x86_64)');
  render(<KiteMobileAppCodeHandoff />);
  expect(screen.queryByLabelText('Verification app shortcuts')).toBeNull();
});

it('shows separate Google Authenticator and Kite links on Android', () => {
  setUserAgent('Mozilla/5.0 (Linux; Android 16; Mobile)');
  render(<KiteMobileAppCodeHandoff />);
  expect(screen.getAllByRole('link')).toHaveLength(2);
  for (const [name, packageId] of [
    ['Open Google Authenticator', 'com.google.android.apps.authenticator2'],
    ['Open Kite', 'com.zerodha.kite3'],
  ]) {
    const link = screen.getByRole('link', { name });
    const href = link.getAttribute('href') || '';
    expect(href).toContain(`package=${packageId}`);
    expect(href).toContain('S.browser_fallback_url=');
    expect(decodeURIComponent(href)).toContain('https://play.google.com/store/apps/details?id=' + packageId);
    expect(href).not.toMatch(/api_key|request_token|totp|password/i);
  }
  expect(screen.getByText(/Return to Sterling and enter the code/)).toBeInTheDocument();
});

it('shows both official iOS App Store fallbacks without undocumented app schemes', () => {
  setUserAgent('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)');
  render(<KiteMobileAppCodeHandoff />);
  expect(screen.getByRole('link', { name: 'Open Google Authenticator' })).toHaveAttribute(
    'href', 'https://apps.apple.com/in/app/google-authenticator/id388497605',
  );
  expect(screen.getByRole('link', { name: 'Open Kite' })).toHaveAttribute(
    'href', 'https://apps.apple.com/in/app/zerodha-kite-trade-invest/id1449453802',
  );
});
