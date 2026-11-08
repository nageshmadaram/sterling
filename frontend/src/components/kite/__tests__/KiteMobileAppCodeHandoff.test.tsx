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

it('does not render a handoff on desktop', () => {
  setUserAgent('Mozilla/5.0 (X11; Linux x86_64)');
  render(<KiteMobileAppCodeHandoff />);
  expect(screen.queryByLabelText('Kite mobile app handoff')).toBeNull();
});

it('offers a user-triggered Android attempt without including any credentials', () => {
  setUserAgent('Mozilla/5.0 (Linux; Android 16; Mobile)');
  render(<KiteMobileAppCodeHandoff />);
  const link = screen.getByRole('link', { name: 'Try opening Kite app' });
  expect(link).toHaveAttribute('href', expect.stringContaining('package=com.zerodha.kite3'));
  expect(link).toHaveAttribute('href', expect.stringContaining('S.browser_fallback_url='));
  expect(link).toHaveAttribute('target', '_blank');
  expect(link.getAttribute('href')).not.toMatch(/api_key|request_token|totp|password/i);
  expect(screen.getByText(/return to this Sterling tab/i)).toBeInTheDocument();
});

it('uses the official store fallback on iOS rather than an undocumented deep link', () => {
  setUserAgent('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)');
  render(<KiteMobileAppCodeHandoff />);
  expect(screen.getByRole('link', { name: 'Open Kite in the App Store' })).toHaveAttribute(
    'href', 'https://apps.apple.com/in/app/zerodha-kite-trade-invest/id1449453802',
  );
});
