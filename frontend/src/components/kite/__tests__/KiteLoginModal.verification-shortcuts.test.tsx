import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { KiteLoginModal } from '../KiteLoginModal';

const originalUA = Object.getOwnPropertyDescriptor(navigator, 'userAgent');
afterEach(() => {
  cleanup();
  if (originalUA) Object.defineProperty(navigator, 'userAgent', originalUA);
});

it('shows both verification app shortcuts on mobile while manual Kite login waits', () => {
  Object.defineProperty(navigator, 'userAgent', {
    configurable: true, value: 'Mozilla/5.0 (Linux; Android 16; Mobile)',
  });
  render(<KiteLoginModal
    phase="waiting" error={null}
    onRetry={vi.fn()} onDismiss={vi.fn()}
    loginUrl="https://kite.zerodha.com/connect/login"
    onContinue={vi.fn()}
  />);
  expect(screen.getByRole('link', { name: 'Open Google Authenticator' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open Kite' })).toBeInTheDocument();
  expect(screen.getByText(/Finish signing in on the Kite window/)).toBeInTheDocument();
});

it('does not show verification shortcuts after login completes', () => {
  Object.defineProperty(navigator, 'userAgent', {
    configurable: true, value: 'Mozilla/5.0 (Linux; Android 16; Mobile)',
  });
  render(<KiteLoginModal phase="done" error={null} onRetry={vi.fn()} onDismiss={vi.fn()} />);
  expect(screen.queryByRole('link', { name: 'Open Google Authenticator' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Open Kite' })).toBeNull();
});
